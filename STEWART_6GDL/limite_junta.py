"""Rango de movimiento libre de las juntas universales (base y mesa) de la pata MARLUP v1, con interferencia booleana real (manifold).

Por extremo: anclaje (fijo) -- A1 -- cruceta -- A2 -- horquilla/pierna. Se gira th1 alrededor de A1 (cruceta y pierna) y th2 alrededor de A2 ya girado
(solo la pierna). Referencia th1=th2=0: pose del CAD. Libre = volumen de interseccion <= volumen del CAD + UMBRAL mm3 en los 3 pares
(anclaje-cruceta, anclaje-pierna, cruceta-pierna). Deflexion = angulo entre el eje de la pierna y el eje de reposo del anclaje (+-normal de la cara,
con el signo que da la deflexion del CAD: base 27 grados = 180-153, mesa 45 grados). Salida: limite_junta.json
Uso: python limite_junta.py [paso_deg]   (por defecto 5)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh
from scipy.ndimage import label
from scipy.spatial.transform import Rotation as Rot

AQUI = Path(__file__).parent
DATOS = json.loads((AQUI / "pata_cad" / "anclajes.json").read_text(encoding="utf-8"))
UMBRAL = 500.0          # mm3 sobre la base del CAD
RADIO = 330.0           # solo se usa la parte de cada pieza a menos de RADIO mm del centro de junta (las lejanas no pueden tocar)
LIM = 90                # rango de th1, th2 [deg]
PIEZAS = {"base": ("anclaje_base", "cruceta_base", "cuerpo"), "mesa": ("anclaje_sup", "cruceta_sup", "vastago")}
PARES = ("anclaje-cruceta", "anclaje-pierna", "cruceta-pierna")
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


def manifold(nombre, c):
    m = trimesh.load(AQUI / "pata_cuerpos" / f"{nombre}.stl")
    m.merge_vertices()
    M = Manifold(Mesh(vert_properties=np.array(m.vertices, np.float32), tri_verts=np.array(m.faces, np.uint32)))
    caja = Manifold.cube([2 * RADIO] * 3, center=True).translate(tuple(c))   # recorte a la zona de la junta
    return M ^ caja


def girar(M, R, c):
    """Manifold girado por la rotacion R alrededor del punto c."""
    t = c - R @ c
    return M.transform(np.hstack([R, t[:, None]]))


def rot(eje, deg):
    return Rot.from_rotvec(np.radians(deg) * unit(eje)).as_matrix()


def vol_inter(A, B):
    return float((A ^ B).volume())


def analizar(clave, paso):
    d = DATOS[clave]
    c = np.array(d["centro_junta"], float)
    n, a1, a2 = unit(d["cara_plana"]["normal"]), unit(d["eje_pasador_anclaje"]), unit(d["eje_pasador_horquilla"])
    u0 = np.array([0.0, 0.0, 1.0])
    s = n if n @ u0 > 0 else -n                          # eje de reposo (deflexion 0): la pierna alineada con s
    defl_cad = float(np.degrees(np.arccos(np.clip(s @ u0, -1, 1))))
    na, nc, np_ = PIEZAS[clave]
    ANC, CRU, PIE = (manifold(x, c) for x in (na, nc, np_))
    ths = np.arange(-LIM, LIM + 1e-9, paso)
    # base del CAD
    base = {"anclaje-cruceta": vol_inter(ANC, CRU), "anclaje-pierna": vol_inter(ANC, PIE), "cruceta-pierna": vol_inter(CRU, PIE)}
    cache = {}

    def evalua(t1, t2):
        k = (round(t1, 3), round(t2, 3))
        if k in cache:
            return cache[k]
        R1 = rot(a1, t1)
        R2 = rot(R1 @ a2, t2) @ R1
        Cr, Pi = girar(CRU, R1, c), girar(PIE, R2, c)
        v = {}
        for nom, A, B in (("anclaje-cruceta", ANC, Cr), ("anclaje-pierna", ANC, Pi), ("cruceta-pierna", Cr, Pi)):
            # caja envolvente previa
            ba, bb = A.bounding_box(), B.bounding_box()
            if any(ba[i] > bb[i + 3] or bb[i] > ba[i + 3] for i in range(3)):
                v[nom] = 0.0
            else:
                v[nom] = vol_inter(A, B)
        ex = {nom: v[nom] - base[nom] for nom in PARES}
        u = R2 @ u0
        r = (u, max(ex.values()) <= UMBRAL, ex)
        cache[k] = r
        return r

    N = len(ths)
    libre = np.zeros((N, N), bool)
    exceso = np.zeros((N, N, 3))
    defl = np.zeros((N, N))
    az = np.zeros((N, N))
    # base ortonormal para el azimut de la deflexion alrededor de s
    e1 = unit(np.cross(s, [1.0, 0, 0]) if abs(s[0]) < 0.9 else np.cross(s, [0, 1.0, 0]))
    e2 = np.cross(s, e1)
    t0 = time.time()
    for i, t1 in enumerate(ths):
        for j, t2 in enumerate(ths):
            u, ok, ex = evalua(t1, t2)
            libre[i, j] = ok
            exceso[i, j] = [ex[p] for p in PARES]
            defl[i, j] = np.degrees(np.arccos(np.clip(u @ s, -1, 1)))
            az[i, j] = np.degrees(np.arctan2(u @ e2, u @ e1)) % 360
    seg = time.time() - t0
    # solo la componente conexa del punto de reposo (4-conectividad): lo que se alcanza sin atravesar una colision
    lab, _ = label(libre)
    i0 = int(np.argmin(abs(ths)))
    alc = lab == lab[i0, i0] if libre[i0, i0] else np.zeros_like(libre)
    # deflexion maxima en alguna direccion
    dmax_any = float(defl[alc].max())
    # cono completo: por sector azimutal, el limite es la menor deflexion de un punto ocupado (o inaccesible) del sector
    nb = 24
    sector = (az // (360 / nb)).astype(int) % nb
    lim_sec = []
    for b in range(nb):
        m = sector == b
        bloq = m & ~alc
        lim_sec.append(float(defl[bloq].min()) if bloq.any() else float(defl[m].max()) if m.any() else np.nan)
    cono = float(np.nanmin(lim_sec))
    # rangos sobre los ejes (paso 1 deg), contiguos desde 0
    def rango(eje):
        r = {}
        pares_lim = {}
        for sg in (-1, 1):
            ult, lim_par = 0, None
            for t in np.arange(1, LIM + 1) * sg:
                u, ok, ex = evalua(t, 0.0) if eje == 1 else evalua(0.0, t)
                if not ok:
                    lim_par = max(ex, key=ex.get)
                    break
                ult = t
            r["min" if sg < 0 else "max"] = float(ult)
            pares_lim["min" if sg < 0 else "max"] = lim_par
        return r, pares_lim
    r1, p1 = rango(1)
    r2, p2 = rango(2)
    # pareja que limita primero: la que mas veces es la peor en los puntos ocupados vecinos al borde de la region libre alcanzable
    from scipy.ndimage import binary_dilation
    borde = binary_dilation(alc) & ~alc
    cuenta = {p: int(((exceso[borde].argmax(axis=1)) == k).sum()) for k, p in enumerate(PARES)}
    return {
        "pieza_pierna": np_, "deflexion_cad_en_reposo_deg": round(defl_cad, 2),
        "angulo_normal_vs_eje_pata_cad_deg": round(float(np.degrees(np.arccos(np.clip(n @ u0, -1, 1)))), 2),
        "deflexion_max_en_alguna_direccion_deg": round(dmax_any, 1),
        "deflexion_max_en_todas_las_direcciones_deg": round(cono, 1),
        "limite_por_sector_azimutal_deg": [round(x, 1) for x in lim_sec],
        "rango_th1_con_th2_0_deg": r1, "rango_th2_con_th1_0_deg": r2,
        "pareja_que_limita_en_rango_th1": p1, "pareja_que_limita_en_rango_th2": p2,
        "pareja_que_limita_primero_en_el_borde_de_la_region_libre": max(cuenta, key=cuenta.get), "conteo_borde_por_pareja": cuenta,
        "volumen_base_cad_mm3": {k: round(v, 1) for k, v in base.items()},
        "umbral_mm3": UMBRAL, "paso_deg": paso, "segundos_malla": round(seg, 1),
        "malla": {"th_deg": ths.tolist(), "libre_y_alcanzable": alc.astype(int).tolist(), "libre_sin_conexion": (libre & ~alc).astype(int).tolist(),
                  "exceso_max_mm3_por_punto": np.round(exceso.max(axis=2), 0).tolist(), "nota": "filas = th1, columnas = th2"},
    }


if __name__ == "__main__":
    paso = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    out = {"convencion": "th1 sobre A1 (cruceta y pierna), th2 sobre A2 girado (solo pierna); deflexion respecto al eje de reposo del anclaje (+-normal de la cara)."}
    for clave in ("mesa", "base"):
        out[clave] = analizar(clave, paso)
        o = out[clave]
        print(clave, {k: o[k] for k in ("deflexion_cad_en_reposo_deg", "deflexion_max_en_alguna_direccion_deg", "deflexion_max_en_todas_las_direcciones_deg",
                                        "rango_th1_con_th2_0_deg", "rango_th2_con_th1_0_deg", "pareja_que_limita_primero_en_el_borde_de_la_region_libre", "segundos_malla")}, flush=True)
    (AQUI / "limite_junta.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
