"""
Lector de datos_render/ (copiado ahi como leer_datos.py). Solo necesita numpy (scipy y trimesh son opcionales).

    from leer_datos import Datos
    D = Datos("datos_render")                 # carpeta con manifest.json, trayectoria.npz, ...
    D.t                                       # tiempos de los datos (cada 10 ms)
    T = D.pose("mesa", t)                     # matriz 4x4 (mundo <- cuerpo), interpolada (lineal + slerp)
    for g in D.geoms:                         # todo lo que hay que dibujar
        M = D.geom_en_el_mundo(g, t)          # 4x4 (mundo <- malla en metros); la malla es D.ruta_malla(g) en mm (x 0.001)
    D.eta(x, y, t)                            # altura de la ola en el mundo
    D.senal("mesa_roll", t)                   # cualquier columna de senales.npz (panel del video)
    D.camara                                  # camara del video original (lookat, distancia, azimut, elevacion, ojo)

`python leer_datos.py [carpeta]` imprime un resumen y comprueba que las mallas existen y que la interpolacion reproduce los datos.
"""

import json
import sys
from pathlib import Path

import numpy as np


def _slerp(q0, q1, s):
    d = float(q0 @ q1)
    if d < 0:
        q1, d = -q1, -d
    if d > 0.9995:
        q = q0 + s * (q1 - q0)
    else:
        th = np.arccos(d)
        q = (np.sin((1 - s) * th) * q0 + np.sin(s * th) * q1) / np.sin(th)
    return q / np.linalg.norm(q)


def _mat(q):
    w, x, y, z = q
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


class Datos:
    def __init__(self, carpeta="datos_render"):
        self.carpeta = Path(carpeta)
        self.manifest = json.loads((self.carpeta / "manifest.json").read_text(encoding="utf-8"))
        tr = np.load(self.carpeta / "trayectoria.npz")
        self.t, self.xpos, self.xquat = tr["t"], tr["xpos"].astype(np.float64), tr["xquat"].astype(np.float64)
        self.cuerpos = [str(c) for c in tr["cuerpos"]]
        self._idx = {c: i for i, c in enumerate(self.cuerpos)}
        self.geoms = self.manifest["geoms"]
        self.camara = self.manifest["camara_video"]
        sen = np.load(self.carpeta / "senales.npz")
        self._cols = [str(c) for c in sen["columnas"]]
        self._sen = sen["datos"].astype(np.float64)
        ol = np.load(self.carpeta / "oleaje.npz")
        self._ola = {k: ol[k] for k in ol.files}

    def _i(self, t):
        t = min(max(t, self.t[0]), self.t[-1])
        i = min(int(np.searchsorted(self.t, t, side="right")) - 1, len(self.t) - 2)
        return i, (t - self.t[i]) / (self.t[i + 1] - self.t[i])

    def pose(self, cuerpo, t):
        i, s = self._i(t)
        b = self._idx[cuerpo]
        T = np.eye(4)
        T[:3, :3] = _mat(_slerp(self.xquat[i, b], self.xquat[i + 1, b], s))
        T[:3, 3] = (1 - s) * self.xpos[i, b] + s * self.xpos[i + 1, b]
        return T

    def geom_en_el_mundo(self, g, t):
        L = np.eye(4)
        L[:3, :3] = _mat(np.array(g["quat"]))
        L[:3, 3] = g["pos"]
        return self.pose(g["cuerpo"], t) @ L

    def ruta_malla(self, g):
        return self.carpeta / "mallas" / g["archivo"]

    def eta(self, x, y, t):
        o = self._ola
        g = min(1.0, t / o["rampa"]) if o["rampa"] > 0 else 1.0
        x, y = np.asarray(x, float), np.asarray(y, float)
        arg = o["k"] * (x[..., None] * o["cx"] + y[..., None] * o["cy"]) - o["w"] * t + o["fase"]
        return g * (o["a"] * np.cos(arg)).sum(-1)

    def senal(self, nombre, t):
        i, s = self._i(t)
        # las senales van a 100 Hz igual que la trayectoria (mismo indice)
        j = self._cols.index(nombre)
        return (1 - s) * self._sen[i, j] + s * self._sen[i + 1, j]


def main(carpeta):
    D = Datos(carpeta)
    m = D.manifest
    print(
        f"{m['descripcion']}\n  {len(D.t)} pasos de {m['simulacion']['paso_datos_s'] * 1e3:.0f} ms = {D.t[-1]:.1f} s, "
        f"{len(D.cuerpos)} cuerpos, {len(D.geoms)} geoms, {len({g['archivo'] for g in D.geoms})} mallas"
    )
    falta = [g["archivo"] for g in D.geoms if not D.ruta_malla(g).exists()]
    assert not falta, f"faltan mallas: {falta}"
    # la interpolacion en un instante de los datos reproduce el dato
    k = len(D.t) // 2
    T = D.pose("mesa", D.t[k])
    assert np.allclose(T[:3, 3], D.xpos[k, D._idx["mesa"]], atol=1e-9)
    # la ola de la base coincide con eta registrada
    b = D._idx["base"]
    e_reg, e_mia = D.senal("eta", D.t[k]), float(D.eta(D.xpos[k, b, 0], D.xpos[k, b, 1], D.t[k]))
    print(
        f"  eta guardada {e_reg:+.4f} m, eta(x, y, t) del oleaje en la base {e_mia:+.4f} m (la guardada es el plano local de la ola; difieren poco)"
    )
    print(f"  camara: {D.camara}")
    print(
        f"  verificacion al guardar: error max de caja envolvente {m['verificacion']['error_max_caja_envolvente_m'] * 1e3:.3f} mm"
    )
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent)
