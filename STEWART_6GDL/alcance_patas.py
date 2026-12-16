"""Verifica que las 6 patas de la Stewart alcanzan las poses pedidas con el cilindro Rexroth CDH1 40/28.

Lee puntos_union_viga_anillo.json. El largo pin a pin del cilindro es L_MIN (retraido) a L_MIN + carrera.
L_MIN = 1004.7 mm = el largo del CAD de v1 (1454.7 entre centros de junta, casi extendido) menos la carrera de 450 mm. Coincide con la hoja del CDH1:
XC 252 + carrera 450 + ojo ~94 = 796 mm pin a pin, mas ~210 mm de herrajes de junta.
No incluye el desfase de las articulaciones respecto de los puntos de union ni choques entre patas.

Uso: python alcance_patas.py [--lmin 1004.7] [--carrera 450]
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

ap = argparse.ArgumentParser()
ap.add_argument("--lmin", type=float, default=1004.7, help="largo retraido entre centros de junta [mm]: el del CAD (1454.7) menos la carrera")
ap.add_argument("--carrera", type=float, default=450.0, help="carrera [mm]")
a = ap.parse_args()

pj = json.loads((Path(__file__).parent / "puntos_union_viga_anillo.json").read_text())
B, T = np.array(pj["base"]), np.array(pj["mesa"])
c = np.array([0, 0, T[:, 2].mean()])
Tl = T - c
print(f"RB {pj['RB']:g} mm, pierna neutra {np.linalg.norm(T - B, axis=1).mean():.0f} mm, cilindro {a.lmin:g} a {a.lmin + a.carrera:g} mm")


def largos(tilt, dz):
    out = []
    defl_b, defl_t = 0.0, 0.0
    for ang in np.radians(np.arange(0, 360, 5)):
        Rm = R.from_rotvec(np.radians(tilt) * np.array([np.cos(ang), np.sin(ang), 0])).as_matrix()
        Pp = (Rm @ Tl.T).T + c + [0, 0, dz]
        out.append(np.linalg.norm(Pp - B, axis=1))
        u = (Pp - B) / np.linalg.norm(Pp - B, axis=1)[:, None]
        defl_b = max(defl_b, float(np.degrees(np.arccos(np.clip(u[:, 2], -1, 1))).max()))          # entre el eje de la pata y la vertical (base)
        defl_t = max(defl_t, float(np.degrees(np.arccos(np.clip(u @ (Rm @ np.array([0, 0, 1.0])), -1, 1))).max()))   # entre la pata y la normal de la mesa
    largos.defl = (defl_b, defl_t)
    return np.array(out)


print("inclinacion  heave   largo min..max   margen   deflexion junta base/mesa")
for tilt in (10, 15, 20, 25, 30):
    for dz in (-100, 0, 100):
        l = largos(tilt, dz)
        m = min(l.min() - a.lmin, a.lmin + a.carrera - l.max())
        print(f"{tilt:8d} deg {dz:+5d} mm  {l.min():5.0f}..{l.max():5.0f} mm  {'OK   ' if m >= 0 else 'FUERA'} {m:5.0f} mm   {largos.defl[0]:4.1f}° / {largos.defl[1]:4.1f}°")
