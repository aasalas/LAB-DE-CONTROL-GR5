"""
Verifica stewart_6gdl.xml contra el ensamble exacto (ensamblador_pata.py / ensamble_completo.py).

Para cada pose de la mesa (inclinacion, direccion, heave) calcula por cinematica inversa el largo de las 6 patas, lo impone con las 6 valvulas
(un PI por pata, Kp = 20, Ki = 10, cada 10 ms; Ki = 1 de MODELOS/MUJOCO tarda ~20 s en vencer el peso) y mide cuando se asienta:
  - error de posicion y de orientacion de la mesa contra la pose pedida;
  - violacion maxima de los cierres (los 12 `connect`);
  - orientacion de cruceta y pierna de las 12 juntas universales contra las del ensamblador y si sus angulos caen en la region libre;
  - cuanto se acerca cada articulacion a su limite.

Uso:
    python verificar_stewart.py                 # las poses de abajo
    python verificar_stewart.py --pose 15,0,0   # una pose: inclinacion [deg], direccion [deg], heave [mm]
    python verificar_stewart.py --ver           # visor 3D pasivo con la ultima pose
"""

import argparse
import sys
from pathlib import Path

import mujoco
import numpy as np
from scipy.spatial.transform import Rotation

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

import ensamblador_pata as EP

import generar_stewart as G

POSES = [(0, 0, 0), (0, 0, 100), (0, 0, -100), (15, 0, 0), (15, 90, 60), (20, 90, -100), (24, 180, 0)]
KP, KI, DT_CTRL = 20.0, 10.0, 0.01
T_RAMPA, T_TOTAL = 3.0, 10.0

B, T, C0, Cb = G.geometria_neutra()
TL = T - C0
# angulos th0 de cada junta en la pose neutra (q = th - th0) y marcos locales del anclaje de la mesa
NEUTRO = {}
for i in range(6):
    u = G.unit(T[i] - B[i])
    NEUTRO[i] = {"base": G.extremo("base", B[i], Cb, u), "mesa": G.extremo("mesa", T[i], C0, u)}


def pose(tilt, azim, dz):
    Rm = Rotation.from_rotvec(np.radians(tilt) * np.array([np.cos(np.radians(azim)), np.sin(np.radians(azim)), 0])).as_matrix()
    return Rm, (Rm @ TL.T).T + C0 + [0, 0, dz]


def simular(m, tilt, azim, dz, ver=None):
    _, P = pose(tilt, azim, dz)
    L = np.linalg.norm(P - B, axis=1) * G.MM
    x_ref = L - G.L_MIN
    d = mujoco.MjData(m)
    jx = [m.joint(f"x{i + 1}").qposadr[0] for i in range(6)]
    x0 = np.array([d.qpos[a] for a in jx])
    if x_ref.min() < 0 or x_ref.max() > G.STROKE:
        return None, f"fuera de carrera: x = {x_ref.min() * 1e3:.0f}..{x_ref.max() * 1e3:.0f} mm (0..{G.STROKE * 1e3:.0f})"
    integ, paso = np.zeros(6), round(DT_CTRL / m.opt.timestep)
    for k in range(int(T_TOTAL / m.opt.timestep)):
        if k % paso == 0:
            s = min(1.0, k * m.opt.timestep / T_RAMPA)
            ref = x0 + (x_ref - x0) * (3 * s**2 - 2 * s**3)
            e = ref - np.array([d.qpos[a] for a in jx])
            integ += e * DT_CTRL
            d.ctrl[:] = np.clip(KP * e + KI * integ, -1, 1)
        mujoco.mj_step(m, d)
        if ver is not None:
            ver.sync()
    return d, None


def evaluar(m, d, tilt, azim, dz):
    Rm, P = pose(tilt, azim, dz)
    mesa = m.body("mesa").id
    pos_err = (d.xpos[mesa] - (C0 + [0, 0, dz]) * G.MM) * 1e3
    R_mj = d.xmat[mesa].reshape(3, 3)
    ang_err = np.degrees(np.linalg.norm(Rotation.from_matrix(R_mj.T @ Rm).as_rotvec()))
    eq = d.efc_type == mujoco.mjtConstraint.mjCNSTR_EQUALITY
    cierre = np.abs(d.efc_pos[eq]).max() * 1e3 if eq.any() else 0.0
    L_mj = (
        np.array([np.linalg.norm(d.xpos[m.body(f"vastago{i + 1}").id] - d.xpos[m.body(f"cuerpo{i + 1}").id]) for i in range(6)])
        * 1e3
    )
    L_ik = np.linalg.norm(P - B, axis=1)
    # angulos de las juntas
    # Orientaciones de cruceta y pierna de las 12 juntas contra las del ensamblador exacto. Se comparan las matrices y no los angulos
    # th1/th2: th2 esta mal condicionado cerca de 85 grados (0.01 grados de orientacion = 0.8 grados de th2).
    err_th, libres, margen = [], 0, np.inf
    for i in range(6):
        n = i + 1
        u = G.unit(P[i] - B[i])
        for clave, J, Rs, C, cuerpos, RA_n in (
            ("base", B[i], np.eye(3), Cb, (f"cruz_b{n}", f"cuerpo{n}"), NEUTRO[i]["base"][0]),
            ("mesa", P[i], Rm, C0 + [0, 0, dz], (f"cruz_t{n}", f"vastago{n}"), NEUTRO[i]["mesa"][0]),
        ):
            n_w, a1_w = EP.entradas(clave, J, Rs, C)
            _, RC_e, RL_e, _, _ = EP._extremo(clave, n_w, a1_w, u)
            RC_w, RL_w = (d.xmat[m.body(c).id].reshape(3, 3) for c in cuerpos)
            err_th += [
                np.degrees(np.linalg.norm(Rotation.from_matrix(A.T @ Bm).as_rotvec())) for A, Bm in ((RC_w, RC_e), (RL_w, RL_e))
            ]
            # th1, th2 que mide MuJoCo (definicion de ensamblador_pata.angulos_junta) para ver si caen en la region libre
            RA_w = (R_mj if clave == "mesa" else np.eye(3)) @ RA_n
            a1, a2 = (G.unit(EP.DATOS[clave][k]) for k in ("eje_pasador_anclaje", "eje_pasador_horquilla"))
            th1 = Rotation.from_matrix(RA_w.T @ RC_w).as_rotvec() @ a1
            th2 = Rotation.from_matrix(Rotation.from_rotvec(th1 * a1).as_matrix().T @ (RA_w.T @ RL_w)).as_rotvec() @ a2
            libres += int(EP.junta_libre(clave, np.degrees(th1), np.degrees(th2)))
    for j in range(m.njnt):
        if m.jnt_limited[j] and m.jnt_type[j] in (mujoco.mjtJoint.mjJNT_HINGE, mujoco.mjtJoint.mjJNT_SLIDE):
            q = d.qpos[m.jnt_qposadr[j]]
            lo, hi = m.jnt_range[j]
            f = np.degrees if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE else (lambda v: v * 1e3)
            margen = min(margen, f(q - lo), f(hi - q))
    return {
        "error_pos_mm": float(np.abs(pos_err).max()),
        "error_ang_deg": float(ang_err),
        "cierre_max_mm": float(cierre),
        "error_largo_pata_mm": float(np.abs(L_mj - L_ik).max()),
        "error_juntas_deg": float(np.max(err_th)),
        "juntas_libres_de_12": libres,
        "margen_al_limite": float(margen),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xml", type=Path, default=AQUI / "stewart_6gdl.xml")
    ap.add_argument("--pose", help="inclinacion,direccion,heave (deg, deg, mm)")
    ap.add_argument("--ver", action="store_true")
    a = ap.parse_args()
    m = mujoco.MjModel.from_xml_path(str(a.xml))
    poses = [tuple(float(v) for v in a.pose.split(","))] if a.pose else POSES
    visor = None
    if a.ver:
        from mujoco import viewer

        visor = viewer.launch_passive(m, mujoco.MjData(m))
    print(
        f"{'inclin':>6} {'dir':>4} {'heave':>6} | {'pos mm':>7} {'ang deg':>8} {'cierre mm':>9} {'pata mm':>8} {'orient deg':>10} {'libres':>6} {'margen':>7}"
    )
    ok_total = True
    for tilt, azim, dz in poses:
        d, motivo = simular(m, tilt, azim, dz, visor)
        if d is None:
            print(f"{tilt:6g} {azim:4g} {dz:6g} | {motivo}")
            continue
        r = evaluar(m, d, tilt, azim, dz)
        ok = r["error_pos_mm"] < 1.0 and r["error_ang_deg"] < 0.1 and r["cierre_max_mm"] < 0.5 and r["error_juntas_deg"] < 0.5
        ok_total &= ok
        print(
            f"{tilt:6g} {azim:4g} {dz:6g} | {r['error_pos_mm']:7.3f} {r['error_ang_deg']:8.4f} {r['cierre_max_mm']:9.4f} {r['error_largo_pata_mm']:8.3f} "
            f"{r['error_juntas_deg']:10.4f} {r['juntas_libres_de_12']:>4}/12 {r['margen_al_limite']:7.2f}  {'OK' if ok else 'REVISAR'}"
        )
    print("RESULTADO:", "todas las poses reproducen el ensamble exacto" if ok_total else "hay poses que NO coinciden")
    if visor is not None:
        visor.close()


if __name__ == "__main__":
    main()
