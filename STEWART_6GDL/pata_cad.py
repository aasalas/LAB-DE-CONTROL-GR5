"""Pata de MARLUP v1: constantes del CAD (largo entre centros de junta, carrera, colores) y las 22 mallas originales de pata_cad/.

El ensamble de la pata en la plataforma lo hace ensamblador_pata.py (por restricciones, con los 6 cuerpos rigidos de pata_cuerpos/).
"""
import glob
import json
from functools import lru_cache
from pathlib import Path

import trimesh

CARPETA = Path(__file__).parent / "pata_cad"
INFO = json.loads((CARPETA / "info.json").read_text())
L_CAD = INFO["L_cad_entre_centros_de_junta"]
CARRERA = INFO["carrera"]
L_MIN, L_MAX = L_CAD - CARRERA, L_CAD                   # entre centros de junta (retraido, extendido)
COLOR = {"pipe1": (0.10, 0.25, 0.70), "connecting_pipe": (0.82, 0.83, 0.85), "rotate": (0.13, 0.13, 0.15), "rotate2": (0.13, 0.13, 0.15),
         "joint_block": (0.13, 0.13, 0.15), "connector1": (0.62, 0.65, 0.70), "connector2": (0.62, 0.65, 0.70), "bolt": (0.55, 0.57, 0.6), "BOLT": (0.55, 0.57, 0.6)}


@lru_cache(maxsize=1)
def _piezas():
    out = []
    for f in sorted(glob.glob(str(CARPETA / "*.stl"))):
        lado, n = Path(f).stem.split("__")
        tipo = n.rsplit("_Cuerpo", 1)[0].rstrip("0123456789").rstrip("_")
        out.append((lado, tipo, trimesh.load(f)))
    return out
