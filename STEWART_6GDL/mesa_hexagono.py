"""Mesa superior de la Stewart: anillo hexagonal (triangulo de puntas cortadas, igual que la base) con el centro vacio.

Hexagono equiangular (todas las esquinas a 120 grados) girado 60 grados respecto de la base: cada par de uniones de la mesa
(angulos 60+-delta, 180+-delta, 300+-delta) queda sobre una punta, y la linea central de la banda pasa por las 6 uniones.
Los lados NO tienen que medir lo mismo ni copiar a la base: el lado corto (punta) se ajusta a las uniones, con `--margen-union`
mm de la union a la esquina, y los lados largos salen de ahi (hexagono equiangular: apotema de los lados = (d_punta + 0.866 L) / 2).
Placa plana de acero (esp), con agujeros de las uniones. z = 0 es la cara inferior de la mesa (plano de las uniones).

Salida: mesa_hexagono.stl y mesa_hexagono.json (huecos, masa y abertura libre).
Uso: python mesa_hexagono.py [--ancho 150] [--esp 12] [--perno 28] [--margen-union 90]
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import shapely.affinity as sa
import shapely.geometry as sg
import trimesh

ap = argparse.ArgumentParser()
ap.add_argument("--ancho", type=float, default=150.0, help="ancho de la banda de la mesa [mm]; debe cubrir el disco de apoyo del anclaje (Ø116 mm, centrado en la junta)")
ap.add_argument("--esp", type=float, default=12.0, help="espesor de la placa [mm]")
ap.add_argument("--margen-union", type=float, default=90.0, help="distancia de cada union a la esquina, sobre la linea central [mm]")
ap.add_argument("--perno", type=float, default=28.0, help="diametro del agujero de las uniones [mm]")
a = ap.parse_args()

AQUI = Path(__file__).parent
pj = json.loads((AQUI / "puntos_union_viga_anillo.json").read_text())
DISCO = 116.0                                         # la cara plana del anclaje es un disco de Ø116 mm centrado en la junta (pata_cad/anclajes.json)
DESFASE = 0.0                                         # la banda va centrada sobre la linea de uniones
RT, D = pj["RT"], math.radians(pj["delta_deg"])
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)

d_s = RT * math.cos(D)
largo = 2 * RT * math.sin(D) + 2 * a.margen_union      # lado corto = el par de uniones + un margen a cada lado
R = d_s + largo * math.sqrt(3) / 2
V = [R * np.array([math.cos(math.radians(g)), math.sin(math.radians(g))]) for g in (0, 120, 240)]
esq = []
for i in range(3):
    esq.append(V[i] + largo * unit(V[(i - 1) % 3] - V[i]))
    esq.append(V[i] + largo * unit(V[(i + 1) % 3] - V[i]))
linea = sa.rotate(sg.Polygon(esq), 60, origin=(0, 0))
linea_b = linea.buffer(-DESFASE, join_style=2)            # linea central de la banda: DESFASE mm hacia adentro de la linea de uniones
anillo = linea_b.buffer(a.ancho / 2, join_style=2).difference(linea_b.buffer(-a.ancho / 2, join_style=2))
hueco = linea_b.buffer(-a.ancho / 2, join_style=2)

mesa = trimesh.creation.extrude_polygon(anillo, a.esp)
mesas = np.array(pj["mesa"])
for q in mesas:
    c = trimesh.creation.cylinder(radius=a.perno / 2, height=3 * a.esp, sections=24)
    c.apply_translation([q[0], q[1], a.esp / 2])
    mesa = trimesh.boolean.difference([mesa, c], engine="manifold")
mesa.export(AQUI / "mesa_hexagono.stl")

# comprobacion: las 6 uniones dentro de la banda
dentro = all(anillo.buffer(1e-6).contains(sg.Point(q[0], q[1])) for q in mesas)
r_libre = hueco.exterior.distance(sg.Point(0, 0))
lados = [round(float(np.linalg.norm(np.array(p1) - np.array(p0))), 1) for p0, p1 in zip(linea.exterior.coords[:-1], linea.exterior.coords[1:])]
libre_union = min(anillo.exterior.distance(sg.Point(q[0], q[1])) for q in mesas) - a.perno / 2
info = {"unidades": "mm", "ancho_banda": a.ancho, "espesor": a.esp, "masa_acero_kg": round(mesa.volume * 7.85e-6, 1),
        "caja": [round(float(x), 1) for x in mesa.extents], "abertura_libre_diametro_inscrito": round(2 * r_libre, 1),
        "abertura_libre_diametro_circunscrito": round(2 * max(math.hypot(*p) for p in hueco.exterior.coords), 1),
        "lados_linea_central_mm": lados, "holgura_agujero_a_borde_mm": round(float(libre_union), 1), "desfase_banda_hacia_el_centro_mm": round(DESFASE, 1), "uniones_en_la_banda": dentro, "disco_del_anclaje_cubierto": bool(a.ancho / 2 >= DISCO / 2 + 10), "agujero_perno": a.perno}
(AQUI / "mesa_hexagono.json").write_text(json.dumps(info, indent=1))
print(info, "watertight", mesa.is_watertight)
