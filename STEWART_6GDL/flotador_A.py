"""Flotador modular A: prisma anular en 6 tramos (3 puntas + 3 lados) con PERFIL DE FONDO integrado en la seccion.

Divisiones: los 6 vertices del anillo (inglete de 60 grados, el mismo plano de sus soldaduras).
Cada tramo es una cascara impresa en PETG rellena de espuma; cuelga de una LAMINA SUPERIOR metalica que a su vez
se atornilla al anillo con la plantilla universal de taladros (21 estaciones x 2 agujeros). Un REVESTIMIENTO
metalico protege la pared del hueco central del encendido del motor.

PERFIL DEL FONDO (DEFINITIVO: fondo en V, ver DECISIONES.md): la seccion transversal es la misma en los 6 tramos
(barrido recto + inglete de 60 grados) y el fondo sube `--pend` grados (15) desde la quilla central hacia ambos bordes,
con aristas vivas. Sin zona plana: evita el slamming y conserva el amortiguamiento de arista.

Salida (mm): flotador_A/ (o flotador_A_impresion/ con --mitad): modulos, laminas, ensamble,
plantilla_taladros_anillo.json, resumen.json, resumen.png.
Uso: python flotador_A.py [--partes 4] [--margen 0] [--pend 15]
"""
import argparse
import json
import math
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import shapely
import shapely.affinity as sa
import shapely.geometry as sg
import trimesh
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("--partes", type=int, default=1, help="parte cada tramo en N partes solo para imprimir (6*N piezas)")
ap.add_argument("--margen", type=float, default=0.0, help="ensanche exterior [mm]; 0 = 70 x K")
ap.add_argument("--pend", type=float, default=15.0, help="pendiente del fondo en V [grados]")
ap.add_argument("--t-sup", type=float, default=0.0, help="espesor lamina superior [mm]; 0 = 3 x K")
ap.add_argument("--rho-sup", type=float, default=2700.0, help="kg/m3 lamina superior (aluminio)")
ap.add_argument("--t-int", type=float, default=0.0, help="espesor del revestimiento interior [mm]; 0 = 1.5 x K")
ap.add_argument("--rho-int", type=float, default=7900.0, help="kg/m3 revestimiento (inox)")
ap.add_argument("--gm-obj", type=float, default=0.0, help="GM objetivo [mm] para dimensionar el lastre; 0 = 30 x K")
ap.add_argument("--cama", type=float, default=250.0, help="lado util de la cama de impresion [mm]")
a = ap.parse_args()

AQUI = Path(__file__).parent
OUT = AQUI / ("flotador_A_impresion" if a.partes > 1 else "flotador_A")
(OUT / "modulos").mkdir(parents=True, exist_ok=True)

pj = json.loads((AQUI / "puntos_union_viga_anillo.json").read_text())
RB, DELTA, BV = pj["RB"], math.radians(pj["delta_deg"]), pj["perfil"]["b"]
K = RB / 200.0                                         # factor respecto de la primera version (RB 200 mm, escala 1:4)
LAM = K / 4.0                                          # escala geometrica respecto del MARLUP original (Froude)
MARGEN = a.margen or 70.0 * K
T_SUP = a.t_sup or round(3.0 * K)
T_INT = a.t_int or round(1.5 * K * 2) / 2
GM_OBJ = a.gm_obj or 30.0 * K

RHO, G = 1000.0, 9.81
_pinfo = AQUI / "pata_cad" / "info.json"
CIL_KG = json.loads(_pinfo.read_text())["masa_estimada_kg"] if _pinfo.exists() else 12.0   # kg por pata: volumen del CAD original x acero x 0.5 (supuesto); CDH1 solo ~12 kg
M_SUP, Z_SUP, ORIGEN_M_SUP = 6.0 * K ** 3, 0.30 * K, "supuesto: 6 kg x K^3"
_rm, _rr = AQUI / "mesa_hexagono.json", AQUI / "riel_mesa.json"
if _rm.exists() and _rr.exists():                      # balance real: mesa + 6 cilindros + carga (cohete, riel, portico)
    _mesa = json.loads(_rm.read_text())["masa_acero_kg"]
    _carga = json.loads(_rr.read_text())["carga_total_kg"]
    _H, _B = pj["H"], pj["perfil"]["b"]
    M_SUP = _mesa + 6 * CIL_KG + _carga
    Z_SUP = (_mesa * (_B + _H) + _carga * (_B + _H - 100.0) + 6 * CIL_KG * (_B + _H / 2)) / M_SUP * 1e-3   # m sobre la cara inferior del anillo (H = altura de los centros de junta de la mesa)
    ORIGEN_M_SUP = f"mesa {_mesa:g} + 6 patas del CAD x {CIL_KG:g} + carga {_carga:g} kg"
KP_ANILLO, KP_SUP = 0.030 * K ** 2, 0.005 * K ** 2
PARED, TAPA, BAJO = 3.0, 8.0, 8.0                      # mm (limites de impresion, no escalan)
ESPUMA, RHO_PETG = 3.0e-8, 1.27e-6                    # kg/mm3
FRANCOBORDO = 0.06 * K                                 # m
LAT = 10.0 * K                                         # mm: taladros a cada lado del alma
R_AGUJERO, R_INSERTO, R_PUERTO = 4.5, 5.5, 22.0        # mm: M8 en la lamina, inserto M8 en el modulo, puerto de llenado Ø44
ZETA = 0.05 + 0.10 * 0.9                              # SUPUESTO: base 0.05 + viscoso 0.10 x factor de arista 0.9 (arista viva ligeramente suavizada por el V)
CASOS = {f"Tp {tp:g} s": tp * math.sqrt(LAM) for tp in (5.5, 7, 11)}  # Hs 2 m reales = 2 x LAM m en el modelo

unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)

D_S = RB * math.cos(DELTA)
L_PUNTA = 2 * RB * math.sin(DELTA) + 2 * BV


def esquinas(d_s, a_len):
    R = d_s + a_len * math.sqrt(3) / 2
    V = [R * np.array([math.cos(math.radians(g)), math.sin(math.radians(g))]) for g in (0, 120, 240)]
    e = []
    for i in range(3):
        e.append(V[i] + a_len * unit(V[(i - 1) % 3] - V[i]))
        e.append(V[i] + a_len * unit(V[(i + 1) % 3] - V[i]))
    return np.array(e)


ESQ = esquinas(D_S, L_PUNTA)                           # linea central del anillo, sentido antihorario

base = trimesh.load(AQUI / "base_viga_H_anillo.stl")
tri = base.vertices[base.faces[base.face_normals[:, 2] > 0.9]][:, :, :2]
huella = unary_union([sg.Polygon(t) for t in tri if sg.Polygon(t).area > 1e-6]).buffer(0.05).buffer(-0.05)
huella = max(huella.geoms, key=lambda g: g.area) if huella.geom_type == "MultiPolygon" else huella
M_ANILLO = base.volume * 7.85e-6                       # kg de acero
hueco = max((sg.Polygon(r) for r in huella.interiors if sg.Polygon(r).area > 5000), key=lambda g: g.area)
exterior = sg.Polygon(huella.exterior).buffer(MARGEN, join_style=2)
planta = exterior.difference(hueco)
LAT_IN, LAT_OUT = -BV / 2, BV / 2 + MARGEN             # extension lateral de la banda respecto de la viga (hacia afuera +)
L0 = (LAT_IN + LAT_OUT) / 2                            # linea central de la banda del modulo

ESTACIONES = []
for k in range(6):
    p0, p1 = ESQ[k], ESQ[(k + 1) % 6]
    u = unit(p1 - p0)
    for o in ([-60 * K, 0, 60 * K] if k % 2 == 0 else [-90 * K, -30 * K, 30 * K, 90 * K]):
        ESTACIONES.append(((p0 + p1) / 2 + u * o, u))


def mayor(g):
    return max(g.geoms, key=lambda q: q.area) if g.geom_type in ("MultiPolygon", "GeometryCollection") else g


def prisma(poly, h, z0):
    poly = shapely.set_precision(poly.simplify(0.01), 0.001)
    m = trimesh.creation.extrude_polygon(poly, h)
    m.apply_translation([0, 0, z0])
    return m


def bool_(op, meshes):
    fn = {"d": trimesh.boolean.difference, "i": trimesh.boolean.intersection, "u": trimesh.boolean.union}[op]
    return fn(meshes, engine="manifold")


def cil(x, y, zc, r, h, n=20):
    c = trimesh.creation.cylinder(radius=r, height=h, sections=n)
    c.apply_translation([x, y, zc])
    return c


def taladros_en(poly, inset=6.0 * K):
    dentro = poly.buffer(-inset)
    res = []
    for c, u in ESTACIONES:
        n = np.array([-u[1], u[0]])
        pts = [c + n * LAT, c - n * LAT]
        if all(dentro.contains(sg.Point(*q)) for q in pts):
            res += [tuple(q) for q in pts]
    return res


# ------------------------------------------------------------------ tramos y mitades
def semiplano_inglete(J, d1, d2):
    nv, w = unit(d1 - d2), unit(d1 + d2)
    return sg.Polygon([J - 4000 * w, J + 4000 * w, J + 4000 * w + 4000 * nv, J - 4000 * w + 4000 * nv])


def region_tramo(k):
    p0, p1, pm, pn = ESQ[k], ESQ[(k + 1) % 6], ESQ[(k - 1) % 6], ESQ[(k + 2) % 6]
    u = unit(p1 - p0)
    return semiplano_inglete(p0, u, unit(pm - p0)).intersection(semiplano_inglete(p1, -u, unit(pn - p1)))


def piezas():
    res = []
    for k in range(6):
        reg = region_tramo(k)
        poly = mayor(planta.intersection(reg))
        nom = f"{'punta' if k % 2 == 0 else 'lado'}_{k // 2 + 1}"
        if a.partes <= 1:
            res.append({"k": k, "nombre": nom, "poly": poly, "reg": reg, "t": (0.0, 1.0)})
            continue
        u = unit(ESQ[(k + 1) % 6] - ESQ[k])
        n = np.array([-u[1], u[0]])
        ts = np.linspace(0.0, 1.0, a.partes + 1)
        for q in range(a.partes):
            m0, m1 = ESQ[k] + (ESQ[(k + 1) % 6] - ESQ[k]) * ts[q], ESQ[k] + (ESQ[(k + 1) % 6] - ESQ[k]) * ts[q + 1]
            semi = reg
            if q > 0:
                semi = semi.intersection(sg.Polygon([m0 + n * 4000, m0 - n * 4000, m0 - n * 4000 + u * 4000, m0 + n * 4000 + u * 4000]))
            if q < a.partes - 1:
                semi = semi.intersection(sg.Polygon([m1 + n * 4000, m1 - n * 4000, m1 - n * 4000 - u * 4000, m1 + n * 4000 - u * 4000]))
            res.append({"k": k, "nombre": f"{nom}{chr(97 + q)}", "poly": mayor(poly.intersection(semi)), "reg": semi, "t": (float(ts[q]), float(ts[q + 1]))})
    return res


def eje_exterior(k):
    p0, p1 = ESQ[k], ESQ[(k + 1) % 6]
    u = unit(p1 - p0)
    n_out = np.array([u[1], -u[0]])                    # normal exterior (anillo antihorario)
    if np.dot(n_out, (p0 + p1) / 2) < 0:
        n_out = -n_out
    return p0, p1, u, n_out


# ------------------------------------------------------------------ perfil de fondo (seccion)
PEND = math.tan(math.radians(a.pend))


def fondo(l):
    """Altura del fondo sobre la quilla [mm] a la coordenada lateral l (hacia afuera +): V con quilla en la linea central."""
    return PEND * abs(l - L0)


def seccion(H):
    """Poligono (lateral, z desde la quilla) de la seccion exterior, con margen lateral sobrante que recorta la planta."""
    ls = np.concatenate([np.arange(LAT_IN - 6, LAT_OUT + 6, 0.5), [LAT_OUT + 6]])
    return sg.Polygon([(float(l), float(fondo(l))) for l in ls] + [(ls[-1], H), (ls[0], H)])


def barra(sec, p, z_bot):
    p0, p1, u, n_out = eje_exterior(p["k"])
    ext = 220.0 * K
    prof = sa.scale(sec, -1, 1, origin=(0, 0))              # x_local = -lateral -> n_left
    b = trimesh.creation.extrude_polygon(prof, np.linalg.norm(p1 - p0) + 2 * ext)
    Mx = np.eye(4)
    Mx[:3, 0], Mx[:3, 1], Mx[:3, 2] = [*(-n_out), 0], [0, 0, 1], [*u, 0]
    Mx[:3, 3] = [*(p0 - u * ext), z_bot]
    b.apply_transform(Mx)
    if b.volume < 0:
        b.invert()
    return b


QUITADO = {}


def quitado(p):
    """Volumen [m3] y altura del centroide sobre la quilla [m] del material que el V quita al prisma plano."""
    if p["nombre"] not in QUITADO:
        pr = prisma(p["poly"], 100.0 * K, 0.0)
        ex = bool_("i", [barra(seccion(100.0 * K), p, 0.0), pr])
        vr = pr.volume - ex.volume
        zr = (pr.volume * pr.center_mass[2] - ex.volume * ex.center_mass[2]) / vr if vr > 1e-6 else 0.0
        QUITADO[p["nombre"]] = (vr * 1e-9, zr * 1e-3)
    return QUITADO[p["nombre"]]


# ------------------------------------------------------------------ modulo (cascara hueca)
def modulo(p, H):
    poly, z_bot = p["poly"], -T_SUP - H
    sec = seccion(H)
    interior = mayor(poly.buffer(-PARED, join_style=2))
    cav = bool_("i", [prisma(interior, H - BAJO - TAPA, z_bot + BAJO), barra(sec.buffer(-PARED, join_style=2), p, z_bot)])
    ext = bool_("i", [prisma(poly, H, z_bot), barra(sec, p, z_bot)])
    pz = bool_("d", [ext, cav])
    tal = taladros_en(poly)
    if not tal:
        c0 = poly.representative_point()
        tal = [(c0.x - 12, c0.y), (c0.x + 12, c0.y)]
    pz = bool_("d", [pz] + [cil(x, y, -T_SUP - TAPA / 2, R_INSERTO, TAPA - 2.0, 16) for x, y in tal])
    cand = [interior.representative_point(), interior.centroid] + [sg.Point(*q) for q in np.array(interior.exterior.coords)[::3]]
    cand = [q for q in cand if interior.buffer(-(R_PUERTO + 2)).contains(q)] or [interior.representative_point()]
    puerto = max(cand, key=lambda q: min([q.distance(sg.Point(*t)) for t in tal] or [1e9]))
    pz = bool_("d", [pz, cil(puerto.x, puerto.y, -T_SUP - TAPA / 2, R_PUERTO, 3 * TAPA, 32)])
    masa = pz.volume * RHO_PETG + cav.volume * ESPUMA
    return pz, masa, tal, (puerto.x, puerto.y)


# ------------------------------------------------------------------ hidrostatica y respuesta
def hidro(poly, masa_hull, extra, ballast=0.0, vr=0.0, zr=0.0):
    xs = np.arange(poly.bounds[0], poly.bounds[2], 1.5)
    ys = np.arange(poly.bounds[1], poly.bounds[3], 1.5)
    X, Y = np.meshgrid(xs, ys)
    ins = shapely.contains_xy(poly, X, Y)
    x, y = X[ins] * 1e-3, Y[ins] * 1e-3
    dA = 1.5e-3 ** 2
    A = ins.sum() * dA
    Iwp = min(np.sum((y - y.mean()) ** 2), np.sum((x - x.mean()) ** 2)) * dA
    kp = Iwp / A
    M = M_ANILLO + M_SUP + masa_hull + ballast + extra["m_lamina_sup"] + extra["m_liner"]
    d = (M / RHO + vr) / A                                 # el perfil quita volumen bajo el agua: el calado crece
    H = d + FRANCOBORDO
    V, ts = M / RHO, T_SUP * 1e-3
    KB = (A * d * d / 2 - vr * zr) / V
    masas = [(M_ANILLO, H + ts + BV / 2 * 1e-3, KP_ANILLO), (M_SUP, H + ts + Z_SUP, KP_SUP), (masa_hull, H / 2, kp), (ballast, 0.03, kp),
             (extra["m_lamina_sup"], H + ts / 2, kp), (extra["m_liner"], (H + ts) / 2, extra["kp_liner"])]
    KG = sum(m * z for m, z, _ in masas) / M
    GM = KB + Iwp / V - KG
    I44 = sum(m * (k + (z - KG) ** 2) for m, z, k in masas)
    C44 = RHO * G * V * GM
    wn = math.sqrt(C44 / (1.25 * I44)) if C44 > 0 else 0.0
    return {"masa_kg": M, "masa_casco_kg": masa_hull, "m_lamina_sup_kg": extra["m_lamina_sup"], "m_liner_kg": extra["m_liner"],
            "lastre_kg": ballast, "vol_quitado_L": vr * 1e3, "A_flotacion_m2": A, "calado_mm": d * 1e3, "alto_modulo_mm": H * 1e3, "GM_mm": GM * 1e3,
            "Tn_alabeo_s": 2 * math.pi / wn if wn > 0 else float("nan"), "wn": wn}


def tilt_rms(wn, zeta, Tp, Hs=2.0 * LAM, ancho=0.5 * K):
    w = np.linspace(0.3, 14, 6000)
    wp = 2 * math.pi / Tp
    S = 5 / 16 * Hs ** 2 * wp ** 4 * w ** -5 * np.exp(-1.25 * (wp / w) ** 4)
    k = w ** 2 / G
    f = np.sinc(k * ancho / 2 / math.pi) ** 2
    Hr = 1 / np.abs(1 - (w / wn) ** 2 + 2j * zeta * w / wn)
    return math.degrees(math.sqrt(np.trapezoid(Hr ** 2 * k ** 2 * f * S, w)))


# ------------------------------------------------------------------ construccion
P = piezas()
poly_total = mayor(unary_union([q["poly"].buffer(2, join_style=2) for q in P]).buffer(-2, join_style=2))
hint = max((sg.Polygon(r) for r in poly_total.interiors), key=lambda g: g.area)
banda = hint.difference(hint.buffer(-T_INT, join_style=2))
pts = np.array([hint.exterior.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, 240)]) * 1e-3
kp_liner = float(np.mean(pts[:, 0] ** 2 + pts[:, 1] ** 2) / 2)

vr = sum(quitado(q)[0] for q in P)
zr = sum(quitado(q)[0] * quitado(q)[1] for q in P) / vr
h_int = fondo(LAT_IN)                                    # el revestimiento interior sube lo que sube el fondo en el borde interior
H, ballast = 170.0 * K, 0.0
for _ in range(8):
    ms = [modulo(q, H) for q in P]
    extra = {"m_lamina_sup": poly_total.area * T_SUP * a.rho_sup * 1e-9,
             "m_liner": banda.area * (H + T_SUP - h_int) * a.rho_int * 1e-9, "kp_liner": kp_liner}
    masa_hull = sum(m for _, m, _, _ in ms)
    ballast = 0.0
    res = hidro(poly_total, masa_hull, extra, ballast, vr, zr)
    while res["GM_mm"] < GM_OBJ and ballast < 40 * K ** 3:
        ballast += 0.25 * K ** 3
        res = hidro(poly_total, masa_hull, extra, ballast, vr, zr)
    if abs(res["alto_modulo_mm"] - H) < 0.5:
        break
    H = res["alto_modulo_mm"]
H = res["alto_modulo_mm"]
ms = [modulo(q, H) for q in P]
tilt = {c: round(tilt_rms(res["wn"], ZETA, tp), 2) for c, tp in CASOS.items()}

# ------------------------------------------------------------------ exportar
conj = []
for q, (m, masa, tal, pto) in zip(P, ms):
    m.export(OUT / "modulos" / f"{q['nombre']}.stl")
    conj.append(m)
trimesh.util.concatenate(conj).export(OUT / "modulos" / "ensamble_modulos.stl")

sup = prisma(poly_total, T_SUP, -T_SUP)
agujeros = [cil(x, y, -T_SUP / 2, R_AGUJERO, 3 * T_SUP, 16) for _, _, t, _ in ms for x, y in t]
agujeros += [cil(pt[0], pt[1], -T_SUP / 2, R_PUERTO + 2, 3 * T_SUP, 32) for *_, pt in ms]
sup = bool_("d", [sup, trimesh.util.concatenate(agujeros)])
liner = prisma(mayor(banda), H + T_SUP - h_int, -H - T_SUP + h_int)
sup.export(OUT / "lamina_superior.stl")
liner.export(OUT / "revestimiento_interior.stl")
trimesh.util.concatenate(conj + [sup, liner]).export(OUT / "ensamble.stl")

(OUT / "plantilla_taladros_anillo.json").write_text(json.dumps(
    {"unidades": "mm", "agujero_diam": 2 * R_AGUJERO, "ala": "inferior del anillo", "lateral_a_cada_lado_del_alma": LAT,
     "estaciones": [{"x": round(float(c[0]), 2), "y": round(float(c[1]), 2), "dir": [round(float(u[0]), 4), round(float(u[1]), 4)]}
                    for c, u in ESTACIONES],
     "nota": "2 taladros por estacion perpendiculares a la viga (M8); 21 estaciones = 42 taladros"}, indent=1))


def caja(poly):
    xy = np.array(sg.Polygon(poly.minimum_rotated_rectangle).exterior.coords)
    return sorted([float(np.linalg.norm(xy[1] - xy[0])), float(np.linalg.norm(xy[2] - xy[1]))])


cajas = [caja(q["poly"]) for q in P]
mayor_pieza = [round(max(c[0] for c in cajas)), round(max(c[1] for c in cajas)), round(H + T_SUP)]
resumen = {"opcion": "A: 6 tramos cortados en los vertices" + (f", cada tramo en {a.partes} partes de impresion" if a.partes > 1 else ""),
           "margen_mm": MARGEN, "fondo": f"V {a.pend} grados, aristas vivas", "piezas": [q["nombre"] for q in P],
           "masa_por_pieza_kg": [round(m, 3) for _, m, _, _ in ms], "taladros_anillo_por_pieza": [len(t) // 2 for _, _, t, _ in ms],
           "pieza_mayor_mm": mayor_pieza, "cabe_en_cama": bool(mayor_pieza[0] <= a.cama and mayor_pieza[1] <= a.cama and mayor_pieza[2] <= a.cama),
           "hidrostatica": {k: round(float(v), 3) for k, v in res.items() if k != "wn"},
           "zeta_supuesto": round(ZETA, 3), "tilt_rms_deg": tilt,
           "supuestos": {"masa_sobre_anillo_kg": round(M_SUP, 1), "origen_masa_sobre_anillo": ORIGEN_M_SUP, "z_sup_m": round(Z_SUP, 2), "K": K, "escala_vs_original": round(LAM, 3), "masa_anillo_kg": round(M_ANILLO, 1)}}
(OUT / "resumen.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False))
print(json.dumps({k: resumen[k] for k in ("opcion", "margen_mm", "fondo", "pieza_mayor_mm", "cabe_en_cama", "masa_por_pieza_kg", "taladros_anillo_por_pieza", "tilt_rms_deg")}, ensure_ascii=False))
print({k: round(float(v), 2) for k, v in res.items() if k != "wn"})

# ------------------------------------------------------------------ figura
cmap = plt.get_cmap("tab10")
fig = plt.figure(figsize=(12, 6))
ax = fig.add_subplot(1, 2, 1, projection="3d")
for m_, col in ((sup, (0.62, 0.64, 0.68)), (liner, (0.45, 0.47, 0.5)), (base, (0.35, 0.45, 0.65))):
    luz = np.clip(m_.face_normals @ np.array([0.4, -0.5, 0.8]), 0.2, 1)
    ax.add_collection3d(Poly3DCollection(m_.vertices[m_.faces], facecolors=[tuple(np.array(col) * (0.5 + 0.5 * l)) for l in luz], edgecolor="none"))
for j, m_ in enumerate(conj):
    col = np.array(cmap(j % 10)[:3])
    luz = np.clip(m_.face_normals @ np.array([0.4, -0.5, 0.8]), 0.2, 1)
    ax.add_collection3d(Poly3DCollection(m_.vertices[m_.faces], facecolors=[tuple(col * (0.45 + 0.55 * l)) for l in luz], edgecolor="none"))
ax.set_xlim(-330 * K, 330 * K)
ax.set_ylim(-330 * K, 330 * K)
ax.set_zlim(-H - 40 * K, 460 * K - H)
ax.set_box_aspect((1, 1, 1))
ax.view_init(-24, -58)                                    # vista desde abajo para ver el fondo
ax.set_title(f"Flotador A, fondo en V {a.pend:g}° (vista inferior)\nGM {res['GM_mm']:.0f} mm, masa {res['masa_kg']:.1f} kg", fontsize=10)
axp = fig.add_subplot(1, 2, 2)
xy = np.array(seccion(70.0 * K).intersection(sg.box(LAT_IN, -1, LAT_OUT, 70.0 * K)).exterior.coords)
axp.fill(xy[:, 0], xy[:, 1], color="#d9dee6", ec="#2b2d33", lw=1.5)
axp.set_aspect("equal")
axp.set_title("Sección del módulo (dentro → afuera)", fontsize=10)
axp.set_xlabel("lateral desde el eje de la viga [mm]")
plt.tight_layout()
plt.savefig(OUT / "resumen.png", dpi=90)
print("ok", OUT)
