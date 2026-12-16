"""
Simula 10 s de stewart_6gdl.xml y graba video_stewart.mp4.

Trayectoria de la mesa: cono de inclinacion (15 grados por defecto) cuya direccion da una vuelta completa en 10 s, mas heave senoidal de +-60 mm
(dos ciclos). Rampa de entrada de 1 s. Las 6 valvulas siguen el largo de cada pata por cinematica inversa con un PI (Kp = 20, Ki = 10, 10 ms).

Uso:
    python video_stewart.py                       # video_stewart.mp4 (10 s, 30 fps, 1280x720)
    python video_stewart.py --tilt 10 --heave 40 --camara juntas
"""

import argparse
import sys
from pathlib import Path

import imageio.v2 as imageio
import mujoco
import numpy as np
from scipy.spatial.transform import Rotation

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

import generar_stewart as G
import verificar_stewart as V


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tilt", type=float, default=15.0, help="inclinacion del cono [deg]")
    ap.add_argument("--heave", type=float, default=60.0, help="amplitud del heave [mm]")
    ap.add_argument("--duracion", type=float, default=10.0)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--camara", default="general")
    ap.add_argument("-o", "--salida", type=Path, default=AQUI / "video_stewart.mp4")
    a = ap.parse_args()

    m = mujoco.MjModel.from_xml_path(str(AQUI / "stewart_6gdl.xml"))
    d = mujoco.MjData(m)
    jx = [m.joint(f"x{i + 1}").qposadr[0] for i in range(6)]
    mesa = m.body("mesa").id
    dt = m.opt.timestep
    paso_ctrl, paso_video = round(V.DT_CTRL / dt), round(1 / (a.fps * dt))
    integ = np.zeros(6)
    r = mujoco.Renderer(m, 720, 1280)
    w = imageio.get_writer(str(a.salida), fps=a.fps, codec="libx264", quality=8, macro_block_size=8)
    pico_pos = pico_ang = 0.0
    for k in range(round(a.duracion / dt)):
        t = k * dt
        if k % paso_ctrl == 0:
            rampa = min(1.0, t / 1.0)
            rampa = 3 * rampa**2 - 2 * rampa**3
            tilt = a.tilt * rampa
            azim = 360.0 * t / a.duracion
            dz = a.heave * rampa * np.sin(2 * np.pi * 2 * t / a.duracion)
            Rm, P = V.pose(tilt, azim, dz)
            ref = np.linalg.norm(P - V.B, axis=1) * G.MM - G.L_MIN
            e = ref - np.array([d.qpos[j] for j in jx])
            integ += e * V.DT_CTRL
            d.ctrl[:] = np.clip(V.KP * e + V.KI * integ, -1, 1)
        mujoco.mj_step(m, d)
        if k % paso_video == 0:
            r.update_scene(d, camera=a.camara)
            w.append_data(r.render())
            pico_pos = max(pico_pos, float(np.abs(d.xpos[mesa] - (V.C0 + [0, 0, dz]) * G.MM).max() * 1e3))
            pico_ang = max(
                pico_ang, float(np.degrees(np.linalg.norm(Rotation.from_matrix(d.xmat[mesa].reshape(3, 3).T @ Rm).as_rotvec())))
            )
    w.close()
    print(f"escrito {a.salida}")
    print(f"error maximo de seguimiento: {pico_pos:.2f} mm, {pico_ang:.3f} deg (incluye la rampa inicial)")


if __name__ == "__main__":
    main()
