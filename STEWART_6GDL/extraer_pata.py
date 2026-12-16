"""Extrae UNA pata completa del CAD original de MARLUP v1 (cilindro, vastago, conectores, horquillas, tornillos) y la guarda en pata_cad/.

Fuente: LAB-DE-CONTROL-GR5/RENDER/cad/*.stl (mm, Y arriba; son las mallas de los File Solid de Model_aaron.slx, ensamble ably.SLDASM).
Marco de salida (mm): origen en el centro de la junta de la base, eje +z hacia la junta de la mesa.
  pata_cad/<cuerpo|vastago>__<pieza>.stl   una malla por pieza. "cuerpo" va fijo a la base (horquilla de la base, pipe1, conectores,
                                           tapas); "vastago" se desliza (connecting_pipe Cuerpo5, horquillas y bloque de la mesa).
  pata_cad/info.json    largo entre centros de junta del CAD (pose casi extendida), carrera, masa estimada.
Uso: python extraer_pata.py
"""
import glob
import json
from pathlib import Path

import numpy as np
import trimesh

CAD = Path(__file__).resolve().parents[1] / "RENDER" / "cad"
OUT = Path(__file__).parent / "pata_cad"
OUT.mkdir(exist_ok=True)
CAD_Z = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)             # Y arriba -> Z arriba


def tipo(f):
    n = Path(f).stem.replace("marlup_ably_", "")
    return n.rsplit("_Cuerpo", 1)[0].rstrip("0123456789").rstrip("_"), n


piezas = []
for f in sorted(glob.glob(str(CAD / "*.stl"))):
    t, n = tipo(f)
    if t in ("base", "Triangular"):
        continue
    m = trimesh.load(f)
    m.vertices = m.vertices @ CAD_Z.T
    piezas.append((t, n, m))
bl = {n: m.bounds.mean(0) for t, n, m in piezas}
jb = {n: c for n, c in bl.items() if n.startswith("joint_block_")}
base_j = [jb["joint_block_1_Cuerpo1"], jb["joint_block_3_Cuerpo1"], jb["joint_block_5_Cuerpo1"]]
top_j = [jb["joint_block_2_Cuerpo1"], jb["joint_block_4_Cuerpo1"], jb["joint_block_6_Cuerpo1"]]
Pb, Pt = base_j[0], top_j[0]                                             # pata 1
u = (Pt - Pb) / np.linalg.norm(Pt - Pb)
L_CAD = float(np.linalg.norm(Pt - Pb))


def param(c):
    d = c - Pb
    s = float(d @ u)
    return s / L_CAD, float(np.linalg.norm(d - s * u))


# marco local: z = eje de la pata
z = u
x = np.cross([0, 0, 1.0], z)
x = x / np.linalg.norm(x)
y = np.cross(z, x)
Rm = np.vstack([x, y, z])
cuerpo, vastago, lista = [], [], []
for t, n, m in piezas:
    s, r = param(m.bounds.mean(0))
    if r > 160 or not (-0.2 < s < 1.15):
        continue
    arriba = n.startswith("connecting_pipe_1_Cuerpo5") or s > 0.80
    mm = m.copy()
    mm.vertices = (mm.vertices - Pb) @ Rm.T
    lado = "vastago" if arriba else "cuerpo"
    (vastago if arriba else cuerpo).append(mm)
    mm.export(OUT / f"{lado}__{n}.stl")
    lista.append((n, round(s, 2), round(r), lado))
# las piezas de las patas 2 y 3 quedan fuera por la distancia al eje; se avisa de lo que entro
for it in lista:
    print(it)
vol_cm3 = sum(m.volume for m in cuerpo + vastago) * 1e-3
masa = vol_cm3 * 7.85e-3 * 0.5                       # kg: volumen del CAD x acero x 0.5 (SUPUESTO: piezas parcialmente huecas)
def _vec_centro(P, centro):
    d = Rm @ (centro - P)
    return float(np.degrees(np.arctan2(d[1], d[0])))


psi_b = _vec_centro(Pb, np.mean(base_j, axis=0))        # direccion (en el marco local) del centro de la base visto desde la junta de la base
psi_t = _vec_centro(Pt, np.mean(top_j, axis=0))         # idem del centro de la mesa visto desde la junta de la mesa
def _huella(n, psi):
    v = (trimesh.load(CAD / f"marlup_ably_{n}.stl").vertices @ CAD_Z.T - Pb) @ Rm.T
    c = np.array([np.cos(np.radians(psi)), np.sin(np.radians(psi))])
    s_ = v[:, :2] @ c
    return {"z": [round(float(v[:, 2].min() - (L_CAD if "rotate_3" in n else 0)), 1), round(float(v[:, 2].max() - (L_CAD if "rotate_3" in n else 0)), 1)],
            "hacia_el_centro": round(float(s_.max()), 1), "hacia_afuera": round(float(-s_.min()), 1)}


esc_sup, esc_inf = _huella("rotate_3_Cuerpo1", psi_t), _huella("rotate_1_Cuerpo1", psi_b)
rod = [m for (t, n, m) in piezas if n.startswith("connecting_pipe_1_Cuerpo5")][0]
rod_len = float(np.sort(rod.bounding_box_oriented.primitive.extents)[-1])
(OUT / "info.json").write_text(json.dumps({"unidades": "mm", "L_cad_entre_centros_de_junta": round(L_CAD, 1), "largo_vastago": round(rod_len, 1), "carrera": 450, "psi_base_deg": round(psi_b, 1), "psi_mesa_deg": round(psi_t, 1), "escuadra_mesa": esc_sup, "escuadra_base": esc_inf,
    "herraje_mesa_sobre_la_junta": round(max(m.bounds[1][2] for m in vastago) - L_CAD, 1), "herraje_base_bajo_la_junta": round(-min(m.bounds[0][2] for m in cuerpo), 1),
    "volumen_cad_cm3": round(vol_cm3), "masa_estimada_kg": round(masa, 1), "piezas": len(lista),
    "nota": "pose casi extendida (la carrera del cilindro es 450): retraido = L_cad - 450. El vastago se desliza a lo largo de +z."}, indent=1))
print("L_CAD", round(L_CAD, 1), "piezas cuerpo", len(cuerpo), "vastago", len(vastago), "masa estimada kg", round(masa, 1))
