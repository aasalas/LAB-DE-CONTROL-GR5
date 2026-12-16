"""
Captura de stewart_6gdl.xml en una pose (la lleva con las 6 valvulas, igual que verificar_stewart.py) y la guarda como PNG.

Uso:
    python vista_stewart.py                              # pose neutra -> vista_stewart.png (camara general)
    python vista_stewart.py --pose 20,90,-100 --camara juntas -o vista_juntas.png
"""

import argparse
import sys
from pathlib import Path

import mujoco
from PIL import Image

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))

import verificar_stewart as V


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pose", default="0,0,0", help="inclinacion,direccion,heave (deg, deg, mm)")
    ap.add_argument("--camara", default="general", help="general | juntas")
    ap.add_argument("-o", "--salida", type=Path, default=AQUI / "vista_stewart.png")
    a = ap.parse_args()
    m = mujoco.MjModel.from_xml_path(str(AQUI / "stewart_6gdl.xml"))
    tilt, azim, dz = (float(v) for v in a.pose.split(","))
    d, motivo = V.simular(m, tilt, azim, dz)
    if d is None:
        sys.exit(motivo)
    r = mujoco.Renderer(m, 720, 1280)
    r.update_scene(d, camera=a.camara)
    Image.fromarray(r.render()).save(a.salida)
    print(f"escrito {a.salida}")


if __name__ == "__main__":
    main()
