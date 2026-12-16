"""
Mallas cerradas del flotador del Stewart para la hidrostatica de MuJoCo (volumen desplazado y centro de carena).

Los modulos del flotador (flotador_A/modulos/ensamble_modulos.stl) son CASCARONES de PETG con una cavidad rellena de espuma, abierta solo por unos
taladros en la tapa. Para el empuje hace falta la ENVOLVENTE exterior (la cavidad esta sellada bajo el agua): se corta cada modulo con planos
horizontales, de cada corte se queda el contorno exterior (se descartan los huecos de las cavidades, pero no la abertura central del anillo) y el
solido resultante se malla con marching cubes. La lamina superior y el revestimiento interior ya son cerrados.

envolvente() devuelve la malla (mm, z arriba, la misma de ensamble_completo); tarda ~12 s y no se guarda (624 mil triangulos = 31 MB).
Comprobacion: V = 2.414 m3 contra 2.405 m3 de flotador_A (area de flotacion x alto - volumen quitado por el fondo en V).
"""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
import trimesh
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
PASO_XY, PASO_Z = 8.0, 8.0  # [mm]


def _contornos(seccion):
    """Contornos EXTERIORES (shapely, coordenadas del mundo, mm) de un corte horizontal de UN modulo: se descartan los huecos (cavidades).
    Un modulo solo no rodea la abertura central, asi que esa no se rellena."""
    plano, T = seccion.to_2D()
    R, t = T[:2, :2], T[:2, 3]
    return [shapely.transform(shapely.Polygon(p.exterior), lambda c: c @ R.T + t) for p in plano.polygons_full]


@lru_cache(maxsize=1)
def envolvente():
    todo = trimesh.load(RAIZ / "flotador_A" / "modulos" / "ensamble_modulos.stl")
    todo.merge_vertices()
    modulos = [c for c in todo.split(only_watertight=False) if c.volume > 1e6]  # los 6 modulos (los tapones de 0 L se ignoran)
    assert len(modulos) == 6, len(modulos)
    (x0, y0, z0), (x1, y1, z1) = todo.bounds
    xs = np.arange(x0 - 4 * PASO_XY, x1 + 4 * PASO_XY, PASO_XY)
    ys = np.arange(y0 - 4 * PASO_XY, y1 + 4 * PASO_XY, PASO_XY)
    zs = np.arange(z0 + PASO_Z / 2, z1, PASO_Z)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    occ = np.zeros((len(xs), len(ys), len(zs) + 2), bool)  # un nivel vacio arriba y abajo para que la malla cierre
    for k, z in enumerate(zs):
        for m in modulos:
            sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
            if sec is None:
                continue
            for g in _contornos(sec):
                occ[:, :, k + 1] |= shapely.contains_xy(g, X, Y)
    campo = gaussian_filter(occ.astype(float), 1.0)
    v, f, _, _ = marching_cubes(campo, 0.5, spacing=(PASO_XY, PASO_XY, PASO_Z))
    v += [xs[0], ys[0], zs[0] - PASO_Z]
    env = trimesh.Trimesh(v, f)
    env.fix_normals()
    if env.volume < 0:
        env.invert()
    return env


def malla_hidro(caras=12000):
    """[(nombre, malla cerrada en mm, z arriba)] que desplazan agua: envolvente de los modulos (decimada a `caras` triangulos conservando el
    volumen: 2.4136 m3 con 20 mil y con 8 mil caras 2.4132), lamina superior y revestimiento interior."""
    return [
        ("modulos", envolvente().simplify_quadric_decimation(face_count=caras)),
        ("lamina", trimesh.load(RAIZ / "flotador_A" / "lamina_superior.stl")),
        ("revestimiento", trimesh.load(RAIZ / "flotador_A" / "revestimiento_interior.stl")),
    ]


if __name__ == "__main__":
    env = envolvente()
    r = json.loads((RAIZ / "flotador_A" / "resumen.json").read_text())["hidrostatica"]
    esperado = r["A_flotacion_m2"] * r["alto_modulo_mm"] * 1e-3 - r["vol_quitado_L"] * 1e-3
    print(
        f"envolvente: {len(env.faces)} triangulos, cerrada = {env.is_watertight}, V = {env.volume * 1e-9:.4f} m3 "
        f"(area de flotacion x alto - volumen quitado por el fondo en V = {esperado:.4f} m3)"
    )
    print("z min/max [mm]:", env.bounds[:, 2].round(1).tolist())
