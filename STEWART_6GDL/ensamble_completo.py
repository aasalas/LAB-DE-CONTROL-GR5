"""Ensamble completo del prototipo (mm, z arriba, z = 0 en la cara inferior del anillo) con UNA sola visualizacion, pensada para iterar rapido.

Junta flotador (modulos, lamina superior de aluminio, revestimiento interior de inox) + base + 6 patas ORIGINALES del CAD de v1 ensambladas por
restricciones (ensamblador_pata.py) + mesa hexagonal + cohete y riel (riel_mesa.py). Dibuja con un rasterizador propio (orden global de caras): unos segundos.

Uso: python ensamble_completo.py [--tilt 0] [--azim-tilt 0] [--dz 0] [--vista 12,-62] [--zoom junta|cx,cy,cz,radio] [--tam 1800x1100] [--exportar]
  --tilt/--azim-tilt/--dz  pose de la mesa (grados, direccion de la inclinacion en grados, heave en mm).
  --vista elev,azim        camara (misma convencion que matplotlib).
  --zoom junta | cx,cy,cz,r  acerca a una junta pata-mesa (o a un punto con su radio en mm).
  --exportar               ademas escribe ensamble_completo.stl, .glb y verificacion_ensamble.json (mas lento).
Salida: ensamble_completo.png
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.transform import Rotation as R

import acabados
import ensamblador_pata
import pata_cad

ap = argparse.ArgumentParser()
ap.add_argument("--tilt", type=float, default=0.0)
ap.add_argument("--azim-tilt", type=float, default=0.0)
ap.add_argument("--dz", type=float, default=0.0)
ap.add_argument("--vista", default="12,-62")
ap.add_argument("--zoom", default=None)
ap.add_argument("--tam", default="1800x1100")
ap.add_argument("--exportar", action="store_true")
ap.add_argument("--para-blender", default=None, help="carpeta: escribe un STL (mm) por material y meta.json para render_colab y termina sin dibujar")
a = ap.parse_args()
t0 = time.time()

AQUI = Path(__file__).parent
pj = json.loads((AQUI / "puntos_union_viga_anillo.json").read_text())
B, T = np.array(pj["base"]), np.array(pj["mesa"])
C0 = np.array([0.0, 0.0, T[:, 2].mean()])
TL = T - C0
F = AQUI / "flotador_A"
FLOT = [(trimesh.load(F / "modulos" / "ensamble_modulos.stl"), "plastico_naranja"),       # modulos de PETG
        (trimesh.load(F / "lamina_superior.stl"), "aluminio"),                            # lamina superior metalica
        (trimesh.load(F / "revestimiento_interior.stl"), "inox")]                         # revestimiento interior metalico
BASE = trimesh.load(AQUI / "base_viga_H_anillo.stl")
MESA0 = trimesh.load(AQUI / "mesa_hexagono.stl")                                          # z = 0: cara inferior de la placa
MESA0.apply_translation([0, 0, pj.get("mesa_offset_placa", 0.0)])                         # la placa va sobre los centros de junta de la mesa
CARGA0 = [trimesh.load(AQUI / n) for n in ("cohete.stl", "riel_mesa.stl")]               # en marco de mundo, pose neutra


def pose(tilt, azim, dz):
    Rm = R.from_rotvec(np.radians(tilt) * np.array([np.cos(np.radians(azim)), np.sin(np.radians(azim)), 0])).as_matrix()
    return Rm, (Rm @ TL.T).T + C0 + [0, 0, dz]


def construir(tilt, azim, dz):
    """([(malla, material)], info de juntas, P, Rm, mesa) de todo el ensamble en la pose dada."""
    Rm, P = pose(tilt, azim, dz)
    patas, info = [], []
    for i in range(6):
        piezas, inf = ensamblador_pata.colocar(B[i], P[i], np.eye(3), Rm, np.array([0.0, 0.0, B[:, 2].mean()]), C0 + [0, 0, dz])
        patas += [(m, ensamblador_pata.MATERIAL[nom]) for nom, m in piezas]
        info.append(inf)
    Mc = np.eye(4)                                                   # cohete y riel (marco de mundo): giran alrededor de C0 y se desplazan dz
    Mc[:3, :3] = Rm
    Mc[:3, 3] = C0 + [0, 0, dz] - Rm @ C0
    Mm = np.eye(4)                                                   # placa (marco local a la altura de las juntas): rotacion y traslado a C0 + dz
    Mm[:3, :3] = Rm
    Mm[:3, 3] = C0 + [0, 0, dz]
    mesa, coh, riel = (m.copy() for m in (MESA0, *CARGA0))
    mesa.apply_transform(Mm)
    coh.apply_transform(Mc)
    riel.apply_transform(Mc)
    items = list(FLOT) + [(BASE, "acero_galvanizado"), (mesa, "placa_mesa"), (coh, "blanco"), (riel, "acero")] + patas
    return items, info, P, Rm, mesa


# ------------------------------------------------------------------ rasterizador (orden global de caras, proyeccion ortografica)
def render(items, vista, ruta, titulo, zoom=None, tam=(1800, 1100), ss=2):
    W, H = tam[0] * ss, tam[1] * ss
    e, az = np.radians(vista[0]), np.radians(vista[1])
    V = np.array([np.cos(e) * np.cos(az), np.cos(e) * np.sin(az), np.sin(e)])         # de la escena hacia la camara
    xc = np.array([-np.sin(az), np.cos(az), 0.0])
    yc = np.cross(V, xc)
    tris, prof, cols = [], [], []
    for m0, mat in items:
        vv, ff = trimesh.remesh.subdivide_to_size(m0.vertices, m0.faces, max_edge=90.0)     # caras chicas: el orden por profundidad deja de fallar
        m = trimesh.Trimesh(vv, ff, process=False)
        v = m.vertices
        px, py, pd = v @ xc, v @ yc, v @ V
        f = m.faces
        tris.append(np.stack([px[f], py[f]], axis=2))
        prof.append(pd[f].mean(axis=1))
        cols.append(np.array(acabados.colores_caras(m, mat, vista)))
    tris, prof, cols = np.concatenate(tris), np.concatenate(prof), np.concatenate(cols)
    if zoom is not None:
        c = np.asarray(zoom[:3], float)
        cx, cy, r = float(c @ xc), float(c @ yc), float(zoom[3])
        sc = min(W, H) / (2.2 * r)
    else:
        xs, ys = tris[:, :, 0], tris[:, :, 1]
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        sc = min((W * 0.94) / (x1 - x0), (H * 0.90) / (y1 - y0))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sx = (tris[:, :, 0] - cx) * sc + W / 2
    sy = H / 2 - (tris[:, :, 1] - cy) * sc + (0 if zoom is not None else H * 0.02)
    orden = np.argsort(prof)                                                           # lejos primero
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    rgb = (cols * 255).astype(np.uint8)
    for i in orden:
        c = tuple(int(x) for x in rgb[i])
        d.polygon([(sx[i, 0], sy[i, 0]), (sx[i, 1], sy[i, 1]), (sx[i, 2], sy[i, 2])], fill=c, outline=c)
    img = img.resize(tam, Image.LANCZOS)
    dd = ImageDraw.Draw(img)
    try:
        fnt = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        fnt = ImageFont.load_default()
    dd.text((24, 18), titulo, fill=(20, 20, 20), font=fnt)
    img.save(ruta)


items, info, P, Rm, mesa = construir(a.tilt, a.azim_tilt, a.dz)
if a.para_blender:                                                    # insumo del render fotorrealista (render_colab/escena_stewart.py)
    carpeta = Path(a.para_blender)
    carpeta.mkdir(parents=True, exist_ok=True)
    grupos = {}
    for m, nombre in items:
        grupos.setdefault(nombre, []).append(m)
    for nombre, ms in grupos.items():
        trimesh.util.concatenate(ms).export(carpeta / f"{nombre}.stl")
    fl = trimesh.util.concatenate([m for m, _ in FLOT])
    lam = FLOT[1][0]
    meta = {"unidades": "mm", "pose": {"tilt": a.tilt, "azim": a.azim_tilt, "dz": a.dz}, "materiales": sorted(grupos),
            "flotador_z_min": float(fl.bounds[0][2]), "cubierta_z": float(lam.bounds[1][2]), "mesa_z_sup": float(mesa.bounds[1][2]),
            "punta_z": float(max(m.bounds[1][2] for m, _ in items)), "centro_xy": [0.0, 0.0],
            "flotador_xy_min": fl.bounds[0][:2].tolist(), "flotador_xy_max": fl.bounds[1][:2].tolist()}
    (carpeta / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"exportado para Blender en {carpeta}: {sorted(grupos)} ({time.time() - t0:.1f} s)")
    raise SystemExit(0)

L = np.linalg.norm(P - B, axis=1)
ok = L.min() >= pata_cad.L_MIN and L.max() <= pata_cad.L_MAX
vista = tuple(float(x) for x in a.vista.split(","))
zoom = None
if a.zoom == "junta":
    Tj = P[0]
    zoom = (Tj[0] * 0.9, Tj[1] * 0.9, Tj[2] - 60, 380.0)
elif a.zoom:
    zoom = tuple(float(x) for x in a.zoom.split(","))
tam = tuple(int(x) for x in a.tam.split("x"))
titulo = (f"Ensamble: inclinación {a.tilt:g}° (dir. {a.azim_tilt:g}°), heave {a.dz:+g} mm | patas {L.min():.0f}..{L.max():.0f} mm "
          f"(rango {pata_cad.L_MIN:.0f}..{pata_cad.L_MAX:.0f}) {'OK' if ok else 'FUERA DE RANGO'} | vista {vista[0]:g}°, {vista[1]:g}°")
render(items, vista, AQUI / "ensamble_completo.png", titulo, zoom, tam)
print(f"ensamble_completo.png en {time.time() - t0:.1f} s | patas {L.min():.0f}..{L.max():.0f} mm {'OK' if ok else 'FUERA'}")

if a.exportar:
    z_base_top, z_mesa_bot = float(BASE.bounds[1][2]), float(mesa.bounds[0][2])
    d = ensamblador_pata.D_CARA
    ev = ensamblador_pata.juntas_de_la_pose(B, P, Rm, np.array([0.0, 0.0, B[:, 2].mean()]), C0 + [0, 0, a.dz])
    verif = {"cara_anclaje_base_vs_tope_de_la_base_mm": round(max(abs((B[i][2] - d) - z_base_top) for i in range(6)), 3),
             "cara_anclaje_mesa_vs_cara_inferior_de_la_placa_mm": round(max(abs((P[i][2] + d) - z_mesa_bot) for i in range(6)), 3),
             "juntas_libres_de_las_12": int(sum(1 for *_, lib in ev if lib)),
             "deflexion_de_la_junta_deg (base, mesa) por pata": [(round(x["base"]["deflexion_deg"], 1), round(x["mesa"]["deflexion_deg"], 1)) for x in info],
             "distancia_cara_a_centro_junta_mm": d, "pose": {"tilt": a.tilt, "azim": a.azim_tilt, "dz": a.dz}}
    (AQUI / "verificacion_ensamble.json").write_text(json.dumps(verif, indent=1, ensure_ascii=False), encoding="utf-8")
    print("verificacion:", verif)
    trimesh.util.concatenate([m for m, _ in items]).export(AQUI / "ensamble_completo.stl")
    acabados.exportar_glb(items, AQUI / "ensamble_completo.glb")
    print(f"exportado STL y GLB ({time.time() - t0:.1f} s)")
