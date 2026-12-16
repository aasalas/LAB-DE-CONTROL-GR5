"""Estudio: que pasa al aumentar el radio de la base inferior (RB) con la pata del CAD (1005..1455 mm entre centros de junta, neutra 1230).

Para cada RB: altura del punto de operacion (centros de junta de la mesa sobre la cara inferior del anillo), inclinacion de las patas, abertura
libre del anillo de la base (para el escape del cohete), y el alcance: inclinacion maxima que entra con la carrera a heave 0 y a +-100 mm, y el
rango de heave puro. La mesa se mantiene (RT fija) o escala con RB (RT = 2/3 RB). Mismos criterios que base_viga_H.py y alcance_patas.py.
Uso: python estudio_base_mayor.py
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

import ensamblador_pata

AQUI = Path(__file__).parent
INFO = json.loads((AQUI / "pata_cad" / "info.json").read_text())
LMAX = INFO["L_cad_entre_centros_de_junta"]
LMIN = LMAX - INFO["carrera"]
LN = (LMIN + LMAX) / 2
D, B, PIV = math.radians(14.0), 160.0, 145.0
RT0 = 2 / 3 * 760.0                                      # mesa del diseno actual
Z_CG_COLA = 420.0                                        # CM del cohete sobre su cola (supuesto del prototipo)


def geom(RB, RT):
    ab = [14, 106, 134, 226, 254, 346]
    at = [46, 74, 166, 194, 286, 314]
    p = lambda r, g, z: np.array([r * math.cos(math.radians(g)), r * math.sin(math.radians(g)), z])
    Pb = np.array([p(RB, g, B + PIV) for g in ab])
    xy_t = [p(RT, g, 0) for g in at]
    dh = np.linalg.norm(Pb[0][:2] - xy_t[0][:2])
    H = PIV + math.sqrt(LN ** 2 - dh ** 2)
    Pt = np.array([p(RT, g, B + H) for g in at])
    return Pb, Pt, dh, H


def alcance(Pb, Pt, tilt, dz):
    c = np.array([0, 0, Pt[:, 2].mean()])
    out = []
    for ang in np.radians(np.arange(0, 360, 5)):
        Rm = R.from_rotvec(np.radians(tilt) * np.array([math.cos(ang), math.sin(ang), 0])).as_matrix()
        out.append(np.linalg.norm((Rm @ (Pt - c).T).T + c + [0, 0, dz] - Pb, axis=1))
    l = np.array(out)
    return min(l.min() - LMIN, LMAX - l.max())


def juntas_ok(Pb, Pt, tilt, dz, paso_az=15):
    """True si en todas las direcciones de inclinacion las 12 juntas caen en la region libre de limite_junta.json."""
    c = np.array([0, 0, Pt[:, 2].mean()])
    cb = np.array([0, 0, Pb[:, 2].mean()])
    for ang in np.radians(np.arange(0, 360, paso_az)):
        Rm = R.from_rotvec(np.radians(tilt) * np.array([math.cos(ang), math.sin(ang), 0])).as_matrix()
        P = (Rm @ (Pt - c).T).T + c + [0, 0, dz]
        for clave, i, t1, t2, ok in ensamblador_pata.juntas_de_la_pose(Pb, P, Rm, cb, c + [0, 0, dz]):
            if not ok:
                return False
    return True


def tilt_max_total(Pb, Pt, dz):
    ok = 0
    for t in np.arange(0, 45.5, 1.0):
        if alcance(Pb, Pt, t, dz) >= 0 and juntas_ok(Pb, Pt, t, dz):
            ok = t
        else:
            break
    return ok


def tilt_max(Pb, Pt, dz):
    ok = 0
    for t in np.arange(0, 60.5, 0.5):
        if alcance(Pb, Pt, t, dz) >= 0:
            ok = t
        else:
            break
    return ok


def heave(Pb, Pt):
    up = dn = 0
    for dz in np.arange(0, 600, 5):
        if alcance(Pb, Pt, 0, dz) >= 0:
            up = dz
        else:
            break
    for dz in np.arange(0, 600, 5):
        if alcance(Pb, Pt, 0, -dz) >= 0:
            dn = dz
        else:
            break
    return dn, up


def abertura(RB):
    d_s = RB * math.cos(D)
    Lp = 2 * RB * math.sin(D) + 2 * B
    Rr = d_s + Lp * math.sqrt(3) / 2
    return 2 * min(d_s - B / 2, Rr / 2 - B / 2)


filas = []
for modo in ("mesa fija (RT 507)", "mesa escala (RT = 2/3 RB)"):
    print(f"\n{modo}: pata neutra {LN:.0f} mm, rango {LMIN:.0f}..{LMAX:.0f}")
    print(" RB    H punto op   pata/vertical  abertura  inclin.max SOLO CARRERA (0/+100/-100)    con LIMITE DE JUNTAS (0/+100/-100)   heave puro (-/+)")
    for RB in (760, 850, 950, 1000, 1050, 1150):
        RT = RT0 if "fija" in modo else RB * 2 / 3
        Pb, Pt, dh, H = geom(RB, RT)
        ab = abertura(RB)
        z_t = B + H - Z_CG_COLA                           # tobera sobre la cubierta
        pluma = 83 + 2 * max(z_t - B, 0) * math.tan(math.radians(12))     # SUPUESTO: semiangulo de la pluma 12 grados
        t0, tp, tn = tilt_max(Pb, Pt, 0), tilt_max(Pb, Pt, 100), tilt_max(Pb, Pt, -100)
        j0, jp, jn = tilt_max_total(Pb, Pt, 0), tilt_max_total(Pb, Pt, 100), tilt_max_total(Pb, Pt, -100)
        hn, hp = heave(Pb, Pt)
        ang = math.degrees(math.asin(dh / LN))
        print(f"{RB:5d}  {H:7.0f}     {ang:6.1f}°    {ab:6.0f}      {t0:5.1f}° / {tp:5.1f}° / {tn:5.1f}°           {j0:5.1f}° / {jp:5.1f}° / {jn:5.1f}°          -{hn:.0f} / +{hp:.0f}")
        filas.append({"modo": modo, "RB": int(RB), "H_mm": int(round(H)), "pata_vs_vertical_deg": float(round(ang, 1)), "abertura_mm": int(round(ab)), "tobera_z_mm": int(round(z_t)),
                      "holgura_pluma_mm": int(round(ab - pluma)), "tilt_max_heave0": float(t0), "tilt_max_con_juntas_h0_p100_n100": [float(j0), float(jp), float(jn)], "tilt_max_heave+100": float(tp), "tilt_max_heave-100": float(tn), "heave_puro": [float(-hn), float(hp)]})
(AQUI / "estudio_base_mayor.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False), encoding="utf-8")
