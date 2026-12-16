"""Comparacion a escala MARLUP v1 contra la plataforma nueva (m, Z arriba, cubierta = z 0), mismos ejes en los tres paneles.

v1: las 54 mallas de LAB-DE-CONTROL-GR5/RENDER/cad (pose exportada del CAD: cilindros casi extendidos; en operacion la mesa baja ~0.28 m),
flotador hexagonal de CAD/Flotador MARLUP.STL y el plato de la mesa (R 0.65 m, 49 mm, de Model_aaron.slx). El cohete es el del render
(cohete.stl) de pie sobre el plato (en el render va a 80 grados sobre una lanzadera de tripode).
Nueva: flotador_A, base, mesa hexagonal, 6 cilindros, riel y cohete del render. Las patas de la plataforma nueva son las MISMAS mallas del CAD
original que las de v1 (pata_cad.py), con el vastago deslizado a la longitud de la pose.
Uso: python comparacion_v1.py   (genera comparacion_v1.png y comparacion_v1.json)
"""
import glob
import json
from pathlib import Path

import matplotlib
import numpy as np
import trimesh

import acabados
import ensamblador_pata

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

AQUI = Path(__file__).parent
V1 = Path(__file__).resolve().parents[1]  # raíz del repo (v1 = MARLUP de 3 pistones)
CAD_Z = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)             # Y arriba -> Z arriba
COL = {"base": (0.62, 0.65, 0.70), "Triangular": (0.62, 0.65, 0.70), "pipe1": (0.10, 0.25, 0.70), "connecting_pipe": (0.82, 0.83, 0.85),
       "connector": (0.62, 0.65, 0.70), "rotate": (0.15, 0.15, 0.17), "joint_block": (0.15, 0.15, 0.17), "bolt": (0.62, 0.65, 0.70), "BOLT": (0.62, 0.65, 0.70)}


def tipo(n):
    return Path(n).stem.replace("marlup_ably_", "").rstrip("0123456789").rstrip("_").split("_")[0] if False else \
        Path(n).stem.replace("marlup_ably_", "").rsplit("_Cuerpo", 1)[0].rstrip("0123456789").rstrip("_")


# ------------------------------------------------------------------ v1
v1 = []
for f in sorted(glob.glob(str(V1 / "RENDER" / "cad" / "*.stl"))):
    m = trimesh.load(f)
    m.vertices = (m.vertices * 1e-3) @ CAD_Z.T
    v1.append((tipo(f), m))
base_i = [m for t, m in v1 if t == "base"][0]
zmin = base_i.bounds[0][2]
rot = [m for t, m in v1 if t == "rotate" and m.bounds.mean(0)[2] - zmin < 0.30]
cxy = np.mean([m.bounds.mean(0)[:2] for m in rot], axis=0)
T0 = np.array([-cxy[0], -cxy[1], -zmin])
for _, m in v1:
    m.apply_translation(T0)
apex = [m for t, m in v1 if t == "Triangular"][0]
z_apex = apex.bounds[1][2]
plato = trimesh.creation.cylinder(radius=0.65, height=0.049, sections=96)
plato.apply_translation([0, 0, z_apex + 0.0245])
flo = trimesh.load(V1 / "CAD" / "Flotador MARLUP.STL")
flo.vertices = (flo.vertices * 1e-3) @ CAD_Z.T
z_plato = z_apex + 0.049


def cohete_en(m_mm, z_cola, xy=(0.0, 0.0)):
    m = m_mm.copy()
    m.apply_scale(1e-3)
    m.apply_translation([xy[0], xy[1], z_cola - m.bounds[0][2]])
    return m


c_render = trimesh.load(AQUI / "cohete.stl")
v1_cohete = cohete_en(c_render, z_plato)

# ------------------------------------------------------------------ nueva
pj = json.loads((AQUI / "puntos_union_viga_anillo.json").read_text())
B, T = np.array(pj["base"]), np.array(pj["mesa"])
FLOT_N = [(trimesh.load(AQUI / "flotador_A" / "modulos" / "ensamble_modulos.stl"), "plastico_naranja"),
          (trimesh.load(AQUI / "flotador_A" / "lamina_superior.stl"), "aluminio"),
          (trimesh.load(AQUI / "flotador_A" / "revestimiento_interior.stl"), "inox")]
for _m, _ in FLOT_N:
    _m.apply_scale(1e-3)
flo_n = trimesh.util.concatenate([m for m, _ in FLOT_N])
base_n = trimesh.load(AQUI / "base_viga_H_anillo.stl")
base_n.apply_scale(1e-3)
mesa_n = trimesh.load(AQUI / "mesa_hexagono.stl")
mesa_n.apply_translation([0, 0, T[:, 2].mean() + pj.get("mesa_offset_placa", 0.0)])
mesa_n.apply_scale(1e-3)
cils = []                                               # las 6 patas son las mallas ORIGINALES del CAD de v1 (pata_cad)
for b, p in zip(B, T):
    for nom, m in ensamblador_pata.colocar(b, p)[0]:
        m.apply_scale(1e-3)
        cils.append((m, ensamblador_pata.MATERIAL[nom]))
riel_a = trimesh.load(AQUI / "riel_mesa.stl")
coh_a = trimesh.load(AQUI / "cohete.stl")
for m in (riel_a, coh_a):
    m.apply_scale(1e-3)
dyn = lambda *ms: [(m, c) for m, c in ms]


def panel_nuevo(coh, riel):
    return FLOT_N + [(base_n, "acero_pintado"), (mesa_n, "placa_mesa")] + cils + [(riel, "acero"), (coh, "blanco")]


MAT_V1 = {"pipe1": "pintura_azul", "connecting_pipe": "cromo", "rotate": "negro", "joint_block": "negro_satinado"}
P1 = [(flo, "plastico_naranja")] + [(m, MAT_V1.get(t, "acero")) for t, m in v1] + [(plato, "gris_oscuro"), (v1_cohete, "blanco")]
paneles = [("MARLUP v1 (CAD real, 3 cilindros)", P1), ("Plataforma nueva (6 cilindros, mismo actuador)", panel_nuevo(coh_a, riel_a))]

# ------------------------------------------------------------------ figura
fig = plt.figure(figsize=(17, 10.5))
for k, (tit, items) in enumerate(paneles):
    ax = fig.add_axes([k * 0.5, 0.08, 0.5, 0.86], projection="3d")
    for m, col in items:
        ax.add_collection3d(Poly3DCollection(m.vertices[m.faces], facecolors=acabados.colores_caras(m, col, (7, -62)), edgecolor="none"))
    ax.set_xlim(-1.7, 1.7)
    ax.set_ylim(-1.7, 1.7)
    ax.set_zlim(-0.95, 3.2)
    ax.set_box_aspect((3.4, 3.4, 3.95), zoom=1.75)
    ax.view_init(7, -62)
    ax.set_axis_off()
    ax.plot([-1.55, -1.55], [1.55, 1.55], [0, 1], color="k", lw=3)           # regla de 1 m
    ax.text(-1.55, 1.55, 1.08, "1 m", fontsize=12, ha="center", weight="bold")
    fig.text(0.25 + 0.5 * k, 0.955, tit, ha="center", fontsize=16, weight="bold")
n = {"float_v1_m": [round(float(x), 2) for x in flo.extents[:2]], "float_nuevo_m": [round(float(x), 2) for x in flo_n.extents[:2]],
     "base_R_v1_m": 0.76, "base_R_nuevo_m": round(pj["RB"] * 1e-3, 3), "razon_base_nuevo_sobre_v1": round(pj["RB"] * 1e-3 / 0.7608, 2),
     "mesa_v1": "plato Ø1.30 m", "mesa_nuevo_m": [round(float(x), 2) for x in mesa_n.extents[:2]],
     "altura_mesa_v1_m (pose CAD)": round(z_plato, 2), "altura_mesa_nuevo_m": round(float(mesa_n.bounds[1][2]), 2),
     "cohete_m": [round(float(coh_a.extents[2]), 2), round(float(coh_a.extents[0]), 3)],
     "pata": "malla original del CAD de v1: 1005 mm retraida, 1455 mm extendida entre centros de junta (carrera 450); neutra 1230 mm"}
(AQUI / "comparacion_v1.json").write_text(json.dumps(n, indent=1, ensure_ascii=False), encoding="utf-8")
fig.text(0.5, 0.012, f"Escala común y mismo actuador (Rexroth CDH1 40/28, 450 mm). Flotador {n['float_v1_m'][0]:g} m (v1) contra {n['float_nuevo_m'][0]:g} × {n['float_nuevo_m'][1]:g} m; base R 0,76 contra {n['base_R_nuevo_m']:g} m (×{n['razon_base_nuevo_sobre_v1']}); "
         f"mesa Ø1,30 m contra {n['mesa_nuevo_m'][0]:g} × {n['mesa_nuevo_m'][1]:g} m\n(hexágono con centro vacío). En v1 el cohete va inclinado sobre un trípode (aquí, de pie).", ha="center", fontsize=12)
plt.savefig(AQUI / "comparacion_v1.png", dpi=75)
print(json.dumps(n, indent=1, ensure_ascii=False))
