"""Prototipo rapido: riel unico 1010 + cohete del render de la lab de control, integrados con la mesa hexagonal.

Cohete = el HPR de RENDER/lanzadera.py (Ø156 mm, cuerpo 1.48 m, ojiva 0.42 m, tobera 0.085 m, 4 aletas en X) a la escala del render
(0.5294, que es casi la de la plataforma): Ø83 mm x 1.05 m. El render NO trae masa ni centro de masa: son parametros (--m-cohete, --cg).
Riel 1010 (25.4 mm, ranuras de 6.4 mm como en el render) a un lado del cohete, en un portico (puente sobre la mesa + dos postes + viga
inferior) con nervios (cartelas) y tirantes. Todo va rigido a la mesa; el pivote (plano de las uniones, centro) coincide con el CM del cohete.

Salida (mm, mismo marco que ensamble_completo): riel_mesa.stl (riel + portico + refuerzos), cohete.stl, riel_mesa.json (masas, desfase
del CM, holguras en poses extremas). Corre antes base_viga_H.py y mesa_hexagono.py.
Uso: python riel_mesa.py [--m-cohete 6] [--cg 0.40] [--riel-sup 1650] [--riel-inf 460]
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import shapely
import shapely.geometry as sg
import trimesh
from scipy.spatial.transform import Rotation as R
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("--m-cohete", type=float, default=6.0, help="masa del cohete con motor [kg] (SUPUESTO)")
ap.add_argument("--cg", type=float, default=0.40, help="CM del cohete medido desde la cola, como fraccion del largo (SUPUESTO)")
ap.add_argument("--riel-sup", type=float, default=1650.0, help="altura del extremo superior del riel sobre el pivote [mm]")
ap.add_argument("--riel-inf", type=float, default=460.0, help="profundidad del extremo inferior del riel bajo el pivote [mm]")
a = ap.parse_args()
AQUI = Path(__file__).parent
pj = json.loads((AQUI / "puntos_union_viga_anillo.json").read_text())
T = np.array(pj["mesa"])
C0 = np.array([0.0, 0.0, T[:, 2].mean()])
ZP = C0[2]                                              # centros de junta de la mesa = pivote del control
OFF = pj.get("mesa_offset_placa", 0.0)                   # la placa empieza OFF mm sobre el pivote
ESP_MESA = json.loads((AQUI / "mesa_hexagono.json").read_text())["espesor"]
S = 0.5294 * 1000.0                                     # m a mm con la escala del render (la del cohete de lanzadera.py)

# ------------------------------------------------------------------ cohete (eje z, cola en z=0)
RC, LB, LO, LT = 0.078 * S, 1.48 * S, 0.42 * S, 0.085 * S
prof = [(0.0, 0.0), (0.045 * S, 0.0), (RC * 0.85, LT), (RC, LT), (RC, LT + LB)]
for u in np.linspace(0.05, 1.0, 14):                    # ojiva tangente aproximada
    prof.append((RC * (1 - u ** 2) ** 0.6, LT + LB + LO * u))
prof[-1] = (0.0, LT + LB + LO)
cohete = trimesh.creation.revolve(np.array(prof), sections=48)
fin = sg.Polygon([(RC - 2, LT + 0.0), (RC + 0.145 * S, LT + 0.17 * S), (RC + 0.145 * S, LT + 0.17 * S + 0.13 * S), (RC - 2, LT + 0.34 * S)])
for k in range(4):
    f = trimesh.creation.extrude_polygon(fin, 0.006 * S)    # poligono en (r, z): se pasa a 3D
    f.vertices = np.c_[f.vertices[:, 0], f.vertices[:, 2] - 0.003 * S, f.vertices[:, 1]]
    f.faces = f.faces[:, ::-1] if np.linalg.det(np.c_[f.vertices[:3]]) < 0 else f.faces
    f.apply_transform(trimesh.transformations.rotation_matrix(math.radians(45 + 90 * k), [0, 0, 1]))
    cohete = trimesh.util.concatenate([cohete, f])
L_COH = LT + LB + LO
Z_CG = a.cg * L_COH
cohete.apply_translation([0, 0, ZP - Z_CG])             # CM del cohete en el pivote, eje en x = y = 0

# ------------------------------------------------------------------ abertura real de la mesa (el portico se adapta a ella)
mesa_stl = trimesh.load(AQUI / "mesa_hexagono.stl")
_t = mesa_stl.vertices[mesa_stl.faces[mesa_stl.face_normals[:, 2] > 0.9]][:, :, :2]
_mh = unary_union([sg.Polygon(t) for t in _t if sg.Polygon(t).area > 1e-6]).buffer(0.05).buffer(-0.05)
ABERT = max((sg.Polygon(r) for r in _mh.interiors if sg.Polygon(r).area > 5000), key=lambda g: g.area)
ANCHO_MESA = json.loads((AQUI / "mesa_hexagono.json").read_text())["ancho_banda"]
SP = max(1.0, (pj["RB"] / 425.0) ** 0.5)                # las secciones del portico crecen con la raiz del tamano

# ------------------------------------------------------------------ riel 1010 y portico
RIEL, D = 25.4, RC + 14.0 + 12.7                        # ancho del riel; separacion al eje (cuerpo + botones + medio riel)
z_ab, z_at = ZP - a.riel_inf, ZP + a.riel_sup
caja = lambda x0, x1, y0, y1, z0, z1: trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0], transform=trimesh.transformations.translation_matrix([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]))
slot = sg.box(-3.2, RIEL / 2 - 6.0, 3.2, RIEL / 2 + 1)
perfil = sg.box(-RIEL / 2, -RIEL / 2, RIEL / 2, RIEL / 2)
for g in range(4):
    perfil = perfil.difference(shapely.affinity.rotate(slot, 90 * g, origin=(0, 0)))
    perfil = perfil.difference(shapely.affinity.rotate(sg.box(-5.5, RIEL / 2 - 5.5, 5.5, RIEL / 2 - 1.8), 90 * g, origin=(0, 0)))
perfil = perfil.difference(sg.Point(0, 0).buffer(3.2))
riel = trimesh.creation.extrude_polygon(perfil, z_at - z_ab)
riel.apply_translation([D, 0, z_ab])
_cuerda = ABERT.intersection(sg.LineString([(D, -3000), (D, 3000)]))
Y_IN = max(abs(c[1]) for c in _cuerda.coords)           # semi-cuerda de la abertura en x = D
Y_P, ESP = Y_IN - 70.0 * SP, 8.0 * SP                   # postes dentro de la abertura
Y_AN = Y_IN + ANCHO_MESA / 2                            # anclaje del puente: centro de la banda
X_EDGE = max(c[0] for c in ABERT.intersection(sg.LineString([(D, 0), (4000, 0)])).coords)
X_AN = X_EDGE + ANCHO_MESA / 2                          # tirante hacia +x: centro de la banda
z_br0, z_br1 = ZP + OFF + ESP_MESA, ZP + OFF + ESP_MESA + 20.0 * SP      # puente apoyado sobre la banda de la mesa
puente = caja(D - 30 * SP, D + 30 * SP, -Y_AN, Y_AN, z_br0, z_br1)
postes = [caja(D - 20 * SP, D + 20 * SP, s * Y_P - ESP / 2, s * Y_P + ESP / 2, z_ab - ESP - 10 * SP, z_br0) for s in (-1, 1)]
viga_inf = caja(D - 30 * SP, D + 30 * SP, -Y_P - ESP / 2, Y_P + ESP / 2, z_ab - ESP - 10 * SP, z_ab - ESP)
placa_pie = caja(D - 40 * SP, D + 40 * SP, -40 * SP, 40 * SP, z_ab - ESP, z_ab)
def cartela(esq, dir_h, sh, sv, esp=6.0 * SP, arriba=True):
    """Triangulo rectangulo de esp mm de espesor: pata horizontal `sh` a lo largo de dir_h (unitario 2D) y pata vertical `sv`."""
    sv = sv if arriba else -sv
    m = trimesh.creation.extrude_polygon(sg.Polygon([(0, 0), (sh, 0), (0, sv)]), esp)
    u, v, w = m.vertices[:, 0], m.vertices[:, 2] - esp / 2, m.vertices[:, 1]
    perp = np.array([-dir_h[1], dir_h[0]])
    m.vertices = np.c_[esq[0] + u * dir_h[0] + v * perp[0], esq[1] + u * dir_h[1] + v * perp[1], esq[2] + w]
    if m.volume < 0:
        m.invert()
    return m


dirs4 = [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)]
cartelas = [cartela([D + (RIEL / 2) * dx, (RIEL / 2) * dy, z_ab], (dx, dy), 55.0, 80.0) for dx, dy in dirs4]               # pie del riel
cartelas_sup = [cartela([D + (RIEL / 2) * dx, (RIEL / 2) * dy, z_br1], (dx, dy), 45.0, 65.0) for dx, dy in dirs4]           # riel con el puente
cartelas_porticos = []
for s_ in (-1, 1):                                       # esquinas del portico (poste con puente y con viga inferior)
    cartelas_porticos += [cartela([D, s_ * (Y_P - ESP / 2), z_br0], (0.0, -s_), 50.0 * SP, 50.0 * SP, arriba=False),
                          cartela([D, s_ * (Y_P - ESP / 2), z_ab - ESP], (0.0, -s_), 50.0 * SP, 50.0 * SP, arriba=True)]
def tirante(p0, p1, r=3.5):
    return trimesh.creation.cylinder(radius=r, segment=[p0, p1], sections=12)
z_t = ZP + 0.45 * a.riel_sup
tirantes = [tirante([D, 0, z_t], [X_AN, 0, z_br0], 3.5 * SP), tirante([D, 0, z_t], [D, Y_AN - 10, z_br1], 3.5 * SP), tirante([D, 0, z_t], [D, -Y_AN + 10, z_br1], 3.5 * SP)]
botones = [trimesh.creation.cylinder(radius=7.0, segment=[[RC, 0, ZP - Z_CG + zb], [D - 6, 0, ZP - Z_CG + zb]], sections=16) for zb in (260.0, 620.0)]
refuerzos = trimesh.util.concatenate(postes + [viga_inf, placa_pie, puente] + cartelas + cartelas_sup + cartelas_porticos + tirantes)
conjunto = trimesh.util.concatenate([riel, refuerzos] + botones)
conjunto.export(AQUI / "riel_mesa.stl")
cohete.export(AQUI / "cohete.stl")

# ------------------------------------------------------------------ masas y desfase del CM
m_riel = 0.74e-3 * (z_at - z_ab)                        # kg (80/20 1010: 0.74 kg/m)
m_ref = refuerzos.volume * 7.85e-6 * 0.85              # acero; 0.85 por agujeros y ranuras
M_MESA = json.loads((AQUI / "mesa_hexagono.json").read_text())["masa_acero_kg"]
masas = [("cohete", a.m_cohete, 0.0), ("riel", m_riel, D), ("portico y refuerzos", m_ref, D)]
M_carga = sum(m for _, m, _ in masas)
e = sum(m * x for _, m, x in masas) / (M_carga + M_MESA)
cm_x = sum(m * x for _, m, x in masas) / M_carga
m_cw = e * (M_carga + M_MESA) / 200.0                   # contrapeso a x = -200 mm para anular el desfase (kg)

# ------------------------------------------------------------------ holguras en poses extremas
base = trimesh.load(AQUI / "base_viga_H_anillo.stl")
tri_ = base.vertices[base.faces[base.face_normals[:, 2] > 0.9]][:, :, :2]
huella = unary_union([sg.Polygon(t) for t in tri_ if sg.Polygon(t).area > 1e-6]).buffer(0.05).buffer(-0.05)
huella = max(huella.geoms, key=lambda g: g.area) if huella.geom_type == "MultiPolygon" else huella
hueco = max((sg.Polygon(r) for r in huella.interiors if sg.Polygon(r).area > 5000), key=lambda g: g.area)
Z_ANILLO = base.bounds[1][2]
mesa = trimesh.load(AQUI / "mesa_hexagono.stl")
tri2 = mesa.vertices[mesa.faces[mesa.face_normals[:, 2] > 0.9]][:, :, :2]
mh = unary_union([sg.Polygon(t) for t in tri2 if sg.Polygon(t).area > 1e-6]).buffer(0.05).buffer(-0.05)
abert_mesa = max((sg.Polygon(r) for r in mh.interiors if sg.Polygon(r).area > 5000), key=lambda g: g.area)
todo = trimesh.util.concatenate([cohete, conjunto])
V0 = todo.vertices


def holgura(tilt, azim, dz):
    Rm = R.from_rotvec(np.radians(tilt) * np.array([math.cos(math.radians(azim)), math.sin(math.radians(azim)), 0])).as_matrix()
    V = (Rm @ (V0 - C0).T).T + C0 + [0, 0, dz]
    sel = V[:, 2] < Z_ANILLO + 1.0                     # vertices a la altura del anillo o del flotador
    pts = shapely.points(V[sel, 0], V[sel, 1])
    d = shapely.distance(pts, hueco.exterior)
    dentro = shapely.contains(hueco, pts)
    return float(np.min(np.where(dentro, d, -d))) if sel.any() else None   # None = nada a la altura del anillo


poses = [(0, 0, 0), (15, 0, 0), (25, 0, 0), (25, 90, 0), (25, 180, 0), (25, 270, 0), (20, 90, 100), (20, 90, -100)]
hol = {f"{t}° azim {az}° heave {dz:+d}": (round(h_, 1) if h_ is not None else "libre (nada a la altura del anillo)") for t, az, dz in poses for h_ in [holgura(t, az, dz)]}
# el cohete pasa por la abertura de la mesa (fija a la mesa): holgura estatica cohete/abertura
Vb = todo.vertices[todo.vertices[:, 2] < ZP + OFF + 1.0]                  # todo lo que cuelga bajo el plano de la mesa debe caber en su abertura
pb = shapely.points(Vb[:, 0], Vb[:, 1])
db = shapely.distance(pb, abert_mesa.exterior)
hol_mesa = float(np.min(np.where(shapely.contains(abert_mesa, pb), db, -db)))
info = {"unidades": "mm", "cohete": {"diametro": round(2 * RC, 1), "largo": round(L_COH, 1), "cg_desde_cola": round(Z_CG, 1), "masa_kg": a.m_cohete, "nota": "masa y CG SUPUESTOS"},
        "riel": {"perfil": "1010 (25.4 mm)", "largo": round(z_at - z_ab, 1), "separacion_al_eje": round(D, 1), "masa_kg": round(m_riel, 2)},
        "refuerzos_y_portico_kg": round(m_ref, 2), "mesa_kg": M_MESA, "carga_total_kg": round(M_carga, 1),
        "desfase_CM_conjunto_mm": round(e, 1), "desfase_CM_de_la_carga_mm": round(cm_x, 1), "contrapeso_a_-200mm_kg": round(m_cw, 2),
        "holgura_minima_a_la_abertura_de_la_base_mm": hol, "holgura_cohete_abertura_mesa_mm": round(hol_mesa, 1),
        "pivote_z": round(ZP, 1)}
(AQUI / "riel_mesa.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(info, indent=1, ensure_ascii=False))
