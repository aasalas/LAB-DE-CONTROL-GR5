"""Base Stewart 6-GDL (topologia A: 6-6 alternado) armada con viga H soldada, en anillo.

El bastidor original de MARLUP usa viga H armada con placas (160 x 160 mm, alas y alma de 20 mm, medido en
CAD/marlup_ably_base_1_Cuerpo1.stl). Aqui el mismo perfil se escala (b = h, tf = tw = t).

Anillo: triangulo con las puntas cortadas, 6 vigas (3 tramos cortos en las puntas + 3 lados largos). En cada
esquina el angulo interior es 120 grados: ingletes a 60 grados del eje. Cada par de uniones de la base queda sobre
el ala superior del tramo de la punta.

Salida (mm, z arriba, z = 0 en la cara inferior de la base): base_viga_H_anillo.stl, lista_de_corte_anillo.md y
puntos_union_viga_anillo.json (las 12 uniones: base y mesa).

Escala: RB 1000 mm (v1 usa 760): una base mas ancha baja el punto de operacion y abre el anillo para el escape (estudio_base_mayor.py). La mesa se mantiene (RT 507 mm). Perfil 160 x 160 x 20 mm como en v1. La pata es la del CAD original (pata_cad.py): entre centros de
junta mide 1005 mm retraida y 1455 mm extendida (carrera 450 mm del Rexroth CDH1 40/28); la pata neutra se fija a media carrera (1230 mm)
y de ahi sale la altura de la mesa. Los puntos de union son los CENTROS DE JUNTA: 120 mm sobre el anillo (como en el CAD).

Uso: python base_viga_H.py [--rb 1000] [--rt 506.67] [--b 160] [--t 20] [--pata 1230] [--piv-base 120]
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import shapely.geometry as sg
import trimesh

ap = argparse.ArgumentParser()
ap.add_argument("--rb", type=float, default=1000.0, help="radio de uniones de la base [mm]")
ap.add_argument("--delta", type=float, default=14.0, help="semiseparacion angular del par [deg]")
ap.add_argument("--rt", type=float, default=506.67, help="radio de las uniones de la mesa [mm] (fijo: no escala con RB)")
ap.add_argument("--pata", type=float, default=1230.0, help="largo neutro de la pata entre centros de junta [mm] (a media carrera)")
ap.add_argument("--piv-base", type=float, default=None, help="altura del centro de la junta de la base sobre el ala superior [mm]; por omision la distancia de la cara plana del anclaje al centro de junta (120, pata_cad/anclajes.json)")
ap.add_argument("--off-placa", type=float, default=None, help="la placa de la mesa empieza esta altura sobre los centros de junta [mm]; por omision la misma distancia cara-centro (120): la cara plana del anclaje queda tangente a la placa")
ap.add_argument("--b", type=float, default=160.0, help="ancho = alto de la viga H [mm]")
ap.add_argument("--t", type=float, default=20.0, help="espesor de alas y alma [mm]")
ap.add_argument("--perno", type=float, default=28.0, help="diametro del agujero de la union [mm]")
ap.add_argument("--out", default=str(Path(__file__).parent))
a = ap.parse_args()

_d_cara = json.loads((Path(__file__).parent / "pata_cad" / "anclajes.json").read_text(encoding="utf-8"))["base"]["distancia_cara_a_centro_junta"]
a.piv_base = a.piv_base if a.piv_base is not None else _d_cara     # la cara plana del anclaje de la base apoya en el ala superior
a.off_placa = a.off_placa if a.off_placa is not None else _d_cara  # la cara plana del anclaje de la mesa apoya en la cara inferior de la placa
B_, T_ = a.b, a.t
BIG = 10_000.0
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)

# ------------------------------------------------------------------ uniones
D = a.delta
ang_b = [0 + D, 120 - D, 120 + D, 240 - D, 240 + D, 360 - D]
ang_t = [60 - D, 60 + D, 180 - D, 180 + D, 300 - D, 300 + D]
polar = lambda r, g, z: [r * math.cos(math.radians(g)), r * math.sin(math.radians(g)), z]
RB, RT = a.rb, a.rt
base_pts = [polar(RB, g, B_ + a.piv_base) for g in ang_b]   # centros de junta: piv_base sobre el ala superior
dh = math.hypot(base_pts[0][0] - polar(RT, ang_t[0], 0)[0], base_pts[0][1] - polar(RT, ang_t[0], 0)[1])
H = a.piv_base + math.sqrt(a.pata ** 2 - dh ** 2)       # altura de los centros de junta de la mesa sobre la cara inferior del anillo
mesa_pts = [polar(RT, g, B_ + H) for g in ang_t]

d_s = RB * math.cos(math.radians(D))                  # distancia centro -> eje del tramo de la punta
sep = 2 * RB * math.sin(math.radians(D))              # separacion entre las dos uniones del par
largo_punta = sep + 2 * B_                            # el par mas un ancho de viga a cada lado

# ------------------------------------------------------------------ esquinas del anillo (linea central)
R = d_s + largo_punta * math.sqrt(3) / 2              # circunradio del triangulo sin truncar
V = [R * np.array([math.cos(math.radians(g)), math.sin(math.radians(g))]) for g in (0, 120, 240)]
esq = []
for i in range(3):
    esq.append(V[i] + largo_punta * unit(V[(i - 1) % 3] - V[i]))
    esq.append(V[i] + largo_punta * unit(V[(i + 1) % 3] - V[i]))

# ------------------------------------------------------------------ perfil H y construccion
perfil = sg.box(-B_ / 2, 0, B_ / 2, T_) | sg.box(-T_ / 2, 0, T_ / 2, B_) | sg.box(-B_ / 2, B_ - T_, B_ / 2, B_)


def prisma_H(p0, p1, ext):
    u = unit(p1 - p0)
    n = np.array([-u[1], u[0]])
    m = trimesh.creation.extrude_polygon(perfil, np.linalg.norm(p1 - p0) + 2 * ext)
    Mx = np.eye(4)
    Mx[:3, 0], Mx[:3, 1], Mx[:3, 2] = [n[0], n[1], 0], [0, 0, 1], [u[0], u[1], 0]
    Mx[:3, 3] = [*(p0 - u * ext), 0]
    m.apply_transform(Mx)
    return m


def huella(p0, p1, cortes):
    u = unit(p1 - p0)
    n = np.array([-u[1], u[0]])
    ext = B_ * 3
    f = sg.Polygon([p0 - u * ext + n * B_ / 2, p1 + u * ext + n * B_ / 2, p1 + u * ext - n * B_ / 2, p0 - u * ext - n * B_ / 2])
    for J, nv, w in cortes:
        f = f.intersection(sg.Polygon([J - BIG * w, J + BIG * w, J + BIG * w + BIG * nv, J - BIG * w + BIG * nv]))
    return f


piezas, lista = [], []
for k in range(6):
    p0, p1, pm, pn = esq[k], esq[(k + 1) % 6], esq[(k - 1) % 6], esq[(k + 2) % 6]
    u = unit(p1 - p0)
    n = np.array([-u[1], u[0]])
    cortes = [(p0, unit(u - unit(pm - p0)), unit(u + unit(pm - p0))),
              (p1, unit(-u - unit(pn - p1)), unit(-u + unit(pn - p1)))]
    f = huella(p0, p1, cortes)
    pieza = trimesh.boolean.intersection([prisma_H(p0, p1, B_ * 3), trimesh.creation.extrude_polygon(f, B_)], engine="manifold")
    piezas.append(pieza)
    largos = []
    for lado in (+1, -1):
        seg = sg.LineString([p0 - u * 5 * B_ + n * lado * (B_ / 2 - 1e-6), p1 + u * 5 * B_ + n * lado * (B_ / 2 - 1e-6)])
        largos.append(f.intersection(seg).length)
    ang = [round(math.degrees(math.acos(abs(float(np.dot(w, u))))), 1) for _, _, w in cortes]
    lista.append({"viga": f"{'punta' if k % 2 == 0 else 'lado'}_{k // 2 + 1}", "centro_mm": round(float(np.linalg.norm(p1 - p0)), 1),
                  "cara_larga_mm": round(max(largos), 1), "cara_corta_mm": round(min(largos), 1), "inglete_con_el_eje_deg": ang})

try:
    malla = trimesh.boolean.union(piezas, engine="manifold")
except Exception as e:
    print("aviso: union booleana no disponible:", e)
    malla = trimesh.util.concatenate(piezas)

for q in base_pts:                                    # agujeros de las uniones en el ala superior
    cil = trimesh.creation.cylinder(radius=a.perno / 2, height=3 * T_, sections=24)
    cil.apply_translation([q[0], q[1], B_ - T_ / 2])
    malla = trimesh.boolean.difference([malla, cil], engine="manifold")

# ------------------------------------------------------------------ salidas
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
malla.export(out / "base_viga_H_anillo.stl")
masa = malla.volume * 7.85e-6                          # mm3 -> kg (acero 7850 kg/m3)
(out / "puntos_union_viga_anillo.json").write_text(json.dumps(
    {"unidades": "mm", "opcion": "A", "layout": "anillo", "RB": RB, "RT": RT, "H": H, "pata_neutra": a.pata, "piv_base": a.piv_base, "mesa_offset_placa": a.off_placa, "delta_deg": D,
     "perfil": {"b": B_, "h": B_, "t": T_}, "base": base_pts, "mesa": mesa_pts, "pata_i": "base[i] -> mesa[i]"}, indent=1))

md = [f"# Lista de corte: base viga H (anillo), acero, {masa:.1f} kg", "",
      f"Perfil H armado con placa: {B_:g} x {B_:g} mm, alas y alma de {T_:g} mm (mismo perfil que el original a escala: alas = alma).", "",
      "| Viga | Largo en eje (mm) | Cara larga (mm) | Cara corta (mm) | Ingletes (ángulo con el eje) |", "|---|---|---|---|---|"]
for r in lista:
    md.append(f"| {r['viga']} | {r['centro_mm']} | {r['cara_larga_mm']} | {r['cara_corta_mm']} | "
              + ", ".join(f"{x:g}°" for x in r["inglete_con_el_eje_deg"]) + " |")
md += ["", "Notas:",
       "- Todas las esquinas son de 120°: cada viga se corta a 60° respecto de su eje (30° respecto de la escuadra); "
       "dos vigas vecinas forman el inglete completo.",
       "- Los largos son los del perfil terminado, medidos sobre el ala. Cortar con holgura de raíz de 1 a 2 mm para la soldadura.",
       "- Con t menor de 6 mm basta soldar a tope con raíz abierta. Con t de 6 mm o más (aquí 20 mm), biselar el borde de las alas y el alma "
       "(30° a 35° por lado) para penetración completa.",
       "- Los agujeros de las uniones van solo en el ala superior del tramo de la punta."]
(out / "lista_de_corte_anillo.md").write_text("\n".join(md), encoding="utf-8")
print(f"masa={masa:.1f} kg bbox={np.round(malla.extents, 1)} watertight={malla.is_watertight}")
for r in lista:
    print(r)
