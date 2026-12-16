"""Sensibilidad al centro de masa (CM) de la carga: carrera de las patas y fuerza estatica en cada cilindro.

Compara girar la mesa sobre su propio centro (pivote en la mesa) contra girarla sobre el CM de la carga (pivote en el CM, el CM no se
traslada), para un CM a altura h sobre el plano de las uniones y un desalineo lateral e. Estatica: 6 fuerzas axiales que equilibran el
peso (mesa + carga). Carga y masa de la mesa son SUPUESTOS (ver DECISIONES.md); no incluye inercia ni friccion de las articulaciones.

Uso: python analisis_centro_masa.py [--carga 57.6] [--lmin 325] [--carrera 450]
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

ap = argparse.ArgumentParser()
ap.add_argument("--carga", type=float, default=57.6, help="masa de la carga (cohete + lanzadera) [kg]")
ap.add_argument("--mesa", type=float, default=20.9, help="masa de la mesa [kg]")
ap.add_argument("--lmin", type=float, default=325.0)
ap.add_argument("--carrera", type=float, default=450.0)
a = ap.parse_args()
G = 9.81
pj = json.loads((Path(__file__).parent / "puntos_union_viga_anillo.json").read_text())
B, T = np.array(pj["base"]), np.array(pj["mesa"])
C0 = np.array([0, 0, T[:, 2].mean()])
TL = T - C0


def pose(tilt, pivote_en_cm, h, e):
    """Devuelve (juntas de la mesa, origen de la mesa, CM real). La mesa se inclina `tilt` grados sobre el eje x."""
    Rm = R.from_rotvec([np.radians(tilt), 0, 0]).as_matrix()
    cm_local = np.array([e, 0.0, h])                  # CM real en el marco de la mesa
    piv = np.array([0.0, 0.0, h])                     # pivote nominal (el que cree el control)
    O = C0 + (piv - Rm @ piv) if pivote_en_cm else C0.copy()
    return (Rm @ TL.T).T + O, O, Rm @ cm_local + O


def estatica(P, O, cm):
    L = np.linalg.norm(P - B, axis=1)
    u = (P - B) / L[:, None]
    A = np.vstack([u.T, np.cross(P - O, u).T])        # fuerzas y momentos respecto de O
    w_c, w_m = a.carga * G, a.mesa * G
    b = np.concatenate([[0, 0, w_c + w_m], np.cross(cm - O, [0, 0, w_c])])
    f = np.linalg.solve(A, b)
    return L, f


def fila(tilt, pivote_en_cm, h, e):
    P, O, cm = pose(tilt, pivote_en_cm, h, e)
    L, f = estatica(P, O, cm)
    margen = min(L.min() - a.lmin, a.lmin + a.carrera - L.max())
    return L.min(), L.max(), margen, np.abs(f).max()


print(f"carga {a.carga:g} kg + mesa {a.mesa:g} kg; cilindro {a.lmin:g}..{a.lmin + a.carrera:g} mm; capacidad CDH1 a 160 bar: empuje 20.1 kN, tiron 10.3 kN")
print("\n1) Inclinacion 20 grados, CM sobre el eje (e = 0): pivote en la mesa contra pivote en el CM")
print(" h CM [mm]   pivote   largo min..max [mm]   margen carrera   fuerza max por pata [N]")
for h in (0, 200, 400, 600, 900):
    for nom, pc in (("mesa", False), ("CM  ", True)):
        lo, hi, m, fm = fila(20, pc, h, 0)
        print(f"{h:8d}     {nom}     {lo:5.0f}..{hi:5.0f}           {m:6.0f} mm        {fm:7.0f}")
print("\n2) Desalineo lateral e del CM (h = 400 mm, 20 grados, pivote en el CM nominal)")
for e in (0, 20, 50, 100):
    lo, hi, m, fm = fila(20, True, 400, e)
    print(f"  e = {e:3d} mm: fuerza max por pata {fm:6.0f} N   margen {m:5.0f} mm")
print("\n3) Pose neutra (0 grados), CM desalineado (h = 400 mm)")
for e in (0, 20, 50, 100):
    _, _, _, fm = fila(0, True, 400, e)
    print(f"  e = {e:3d} mm: fuerza max por pata {fm:6.0f} N")
