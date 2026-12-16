"""Extrae de la pata 1 los 6 cuerpos rigidos y la geometria de los anclajes (cara plana, ejes de pasador).

Entrada: pata_cad/*.stl (ya en el marco local de extraer_pata.py: origen en el centro de joint_block_1, z = eje de la pata).
Salida:  pata_cuerpos/{anclaje_base,cruceta_base,cuerpo,vastago,cruceta_sup,anclaje_sup}.stl
         pata_cad/anclajes.json
Uso: python extraer_anclajes.py
"""
import json
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely.ops import unary_union

AQUI = Path(__file__).parent
PC = AQUI / "pata_cad"
OUT = AQUI / "pata_cuerpos"
OUT.mkdir(exist_ok=True)
L = json.loads((PC / "info.json").read_text())["L_cad_entre_centros_de_junta"]
Z = np.array([0, 0, 1.0])


def carga(n):
    f = list(PC.glob(f"*__{n}.stl")) or list(PC.glob(f"*__{n}_Cuerpo1.stl"))
    assert len(f) == 1, (n, f)
    return f[0].name, trimesh.load(f[0])


def ang(a, b):
    return float(np.degrees(np.arccos(np.clip(abs(a @ b), 0, 1))))      # entre rectas (0..90)


def ang_dir(a, b):
    return float(np.degrees(np.arccos(np.clip(a @ b, -1, 1))))          # entre vectores (0..180)


def familias_cruceta(m):
    """Normales (unitarias) de las 3 familias ortogonales de caras planas de la cruceta (areas > 800 mm2)."""
    fam = []
    for nn, a in sorted(zip(m.facets_normal, m.facets_area), key=lambda t: -t[1]):
        if a < 800:
            continue
        if not any(abs(nn @ f) > 0.99 for f in fam):
            fam.append(nn / np.linalg.norm(nn))
    assert len(fam) >= 3, len(fam)
    return fam[:3]


def puntuacion_oreja(m, p):
    """Area de caras planas de m con normal paralela al pasador p (excluye la cara grande de montaje)."""
    return float(sum(a for nn, a in zip(m.facets_normal, m.facets_area) if abs(nn @ p) > 0.99 and a < 8000))


def cara_apoyo(m, centro):
    """Cara plana mas grande: normal hacia fuera del solido, contorno ordenado, rectangulo minimo."""
    i = int(np.argmax(m.facets_area))
    n = m.facets_normal[i]
    n = n / np.linalg.norm(n)
    tri = m.vertices[m.faces[m.facets[i]]]
    c0 = tri.reshape(-1, 3).mean(0)
    e1 = np.cross(n, [1, 0, 0]) if abs(n[0]) < 0.9 else np.cross(n, [0, 1, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n, e1)
    polys = [Polygon([((p - c0) @ e1, (p - c0) @ e2) for p in t]) for t in tri]
    poly = unary_union([p.buffer(1e-6) for p in polys if p.area > 0]).simplify(1e-3)
    ext = np.array(poly.exterior.coords)[:-1]
    contorno = c0 + ext[:, :1] * e1 + ext[:, 1:] * e2
    rect = np.array(poly.minimum_rotated_rectangle.exterior.coords)[:-1]
    lados = [np.linalg.norm(rect[(k + 1) % 4] - rect[k]) for k in range(4)]
    k = int(np.argmax(lados))
    dmay = (rect[(k + 1) % 4] - rect[k]) / lados[k]
    dir_may = dmay[0] * e1 + dmay[1] * e2
    ancho, largo = sorted([lados[0], lados[1]])
    return {
        "normal": n, "punto": c0, "area": float(m.facets_area[i]), "contorno": contorno,
        "dist_a_junta": float(n @ (c0 - centro)),
        "rect_ancho": float(ancho), "rect_largo": float(largo), "dir_largo": dir_may / np.linalg.norm(dir_may),
        "area_poligono": float(poly.area),
    }


def extremo(nombre, anc, cru, hor, centro):
    fam = familias_cruceta(cru)
    sa = [puntuacion_oreja(anc, p) for p in fam]
    sh = [puntuacion_oreja(hor, p) for p in fam]
    ia = int(np.argmax(sa))                                              # pasador anclaje-cruceta: el de las orejas del anclaje
    ih = max((k for k in range(3) if k != ia), key=lambda k: sh[k])      # pasador cruceta-horquilla
    p_anc, p_hor = fam[ia], fam[ih]
    ax = fam[3 - ia - ih]                                                # familia restante: caras de la cruceta sin pasador
    for v in (p_anc, p_hor, ax):                                         # signo: componente mayor positiva (son rectas)
        if v[np.argmax(abs(v))] < 0:
            v *= -1
    cara = cara_apoyo(anc, centro)
    return {
        "centro_junta": centro.round(3).tolist(),
        "cara_plana": {"normal": cara["normal"].round(5).tolist(), "punto": cara["punto"].round(3).tolist(),
                       "area": round(cara["area"], 1), "contorno": cara["contorno"].round(2).tolist()},
        "eje_pasador_anclaje": p_anc.round(5).tolist(),
        "eje_pasador_horquilla": p_hor.round(5).tolist(),
        "eje_cruceta_paralelo_pata": ax.round(5).tolist(),
        "distancia_cara_a_centro_junta": round(cara["dist_a_junta"], 2),
        "angulos_deg": {
            "pasador_anclaje_vs_eje_pata": round(ang(p_anc, Z), 2),
            "pasador_horquilla_vs_eje_pata": round(ang(p_hor, Z), 2),
            "entre_pasadores": round(ang(p_anc, p_hor), 2),
            "normal_cara_vs_eje_pata": round(ang_dir(cara["normal"], Z), 2),
            "normal_cara_vs_pasador_anclaje": round(ang(cara["normal"], p_anc), 2),
        },
        "diagnostico_orejas": {"area_orejas_anclaje_por_familia": [round(x) for x in sa], "area_orejas_horquilla_por_familia": [round(x) for x in sh]},
        "angulo_eje_cruceta_vs_eje_pata": round(ang(ax, Z), 2),
        "rect_minimo_cara": {"ancho": round(cara["rect_ancho"], 1), "largo": round(cara["rect_largo"], 1),
                             "direccion_largo": cara["dir_largo"].round(4).tolist(), "area_poligono": round(cara["area_poligono"], 1)},
    }, p_anc, p_hor


# --- carga de las 22 piezas
nombres = ["BOLT_M27x2_1", "BOLT_M27x2_2", "BOLT_M27x2_3", "BOLT_M27x2_4", "BOLT_M27x2_5", "BOLT_M27x2_6", "bolt_M14_60_1",
           "connecting_pipe_1_Cuerpo1", "connecting_pipe_1_Cuerpo2", "connecting_pipe_1_Cuerpo3", "connecting_pipe_1_Cuerpo4",
           "connecting_pipe_1_Cuerpo5", "connecting_pipe_1_Cuerpo6", "connector1_1", "connector2_1", "joint_block_1", "joint_block_2",
           "pipe1_1", "rotate_1", "rotate_2", "rotate_3", "rotate2_1"]
P = {n: carga(n)[1] for n in nombres}
assert len(P) == 22
Vtot = sum(m.volume for m in P.values())

cb, cs = np.zeros(3), np.array([0, 0, L])
cb, cs = P["joint_block_1"].bounds.mean(0), P["joint_block_2"].bounds.mean(0)
print("centros junta (marco local):", cb.round(2), cs.round(2))
eb, pb_anc, pb_hor = extremo("base", P["rotate_1"], P["joint_block_1"], P["rotate_2"], cb)
es, ps_anc, ps_hor = extremo("mesa", P["rotate_3"], P["joint_block_2"], P["rotate2_1"], cs)

# --- asignacion de pernos: por eje (el perno es paralelo al pasador que atraviesa) y se comprueba con la distancia
grupos = {"anclaje_base": ["rotate_1"], "cruceta_base": ["joint_block_1"],
          "cuerpo": ["rotate_2", "connector1_1", "connector2_1", "pipe1_1"] + [f"connecting_pipe_1_Cuerpo{k}" for k in (1, 2, 3, 4, 6)],
          "vastago": ["connecting_pipe_1_Cuerpo5", "rotate2_1"], "cruceta_sup": ["joint_block_2"], "anclaje_sup": ["rotate_3"]}
asig = []
for n in nombres:
    if not n.lower().startswith("bolt"):
        continue
    m = P[n]
    c = m.bounds.mean(0)
    eje = m.bounding_box_oriented.primitive.transform[:3, :3][:, int(np.argmax(m.bounding_box_oriented.primitive.extents))]
    arriba = c[2] > L / 2
    cand = {"anclaje_sup": ps_anc, "vastago": ps_hor} if arriba else {"anclaje_base": pb_anc, "cuerpo": pb_hor}
    g_axis = {k: ang(eje, v) for k, v in cand.items()}
    dist = {k: float(np.min(trimesh.proximity.closest_point(P[{"anclaje_sup": "rotate_3", "vastago": "rotate2_1", "anclaje_base": "rotate_1", "cuerpo": "rotate_2"}[k]], m.vertices[::20])[1])) for k in cand}
    k = min(g_axis, key=g_axis.get) if min(g_axis.values()) < 10 else min(dist, key=dist.get)
    grupos[k].append(n)
    asig.append((n, k, {a: round(b, 1) for a, b in g_axis.items()}, {a: round(b, 1) for a, b in dist.items()}))
    print("perno", n, "->", k, "| ang con pasadores", {a: round(b, 1) for a, b in g_axis.items()}, "| dist a piezas (mm)", {a: round(b, 1) for a, b in dist.items()})

todas = sorted(sum(grupos.values(), []))
assert todas == sorted(nombres), "cada pieza exactamente una vez"
Vsum = 0
for g, lista in grupos.items():
    m = trimesh.util.concatenate([P[n] for n in lista])
    m.export(OUT / f"{g}.stl")
    v = sum(P[n].volume for n in lista)
    Vsum += v
    print(f"{g:13s} {len(lista):2d} piezas  vol {v/1e3:9.1f} cm3  {lista}")
print(f"suma volumenes 6 STL {Vsum/1e3:.1f} cm3 vs 22 piezas {Vtot/1e3:.1f} cm3")

r = eb["rect_minimo_cara"]
res = {"unidades": "mm", "marco": "local de la pata (origen en centro joint_block_1, z = eje de la pata), el de extraer_pata.py",
       "base": eb, "mesa": es,
       "cuña_mesa": {"ancho_x_largo_mm": [es["rect_minimo_cara"]["ancho"], es["rect_minimo_cara"]["largo"]],
                     "direccion_dimension_mayor_marco_local": es["rect_minimo_cara"]["direccion_largo"]},
       "asignacion": {g: l for g, l in grupos.items()}, "volumen_cm3": round(Vsum / 1e3, 1)}
(PC / "anclajes.json").write_text(json.dumps(res, indent=1))
for k in ("base", "mesa"):
    e = res[k]
    print(k, "dist cara-junta", e["distancia_cara_a_centro_junta"], "normal", e["cara_plana"]["normal"], "area", e["cara_plana"]["area"], "ptos contorno", len(e["cara_plana"]["contorno"]), e["angulos_deg"], e["diagnostico_orejas"])
print("rect mesa", res["cuña_mesa"], "area poligono", es["rect_minimo_cara"]["area_poligono"])
