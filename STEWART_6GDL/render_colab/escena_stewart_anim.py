"""MARLUP v2 (Stewart 6-GDL) sobre el mar: video vertical 1080x1920 a 30 fps desde la simulacion de MuJoCo (datos_render/), cuadro a cuadro en Cycles.

NO simula: lee trayectoria.npz / oleaje.npz con leer_datos.Datos. Un objeto de Blender por geom (73), mallas importadas una sola vez (por archivo+material),
en cada cuadro matrix_world = D.geom_en_el_mundo(g, t). Camara FIJA (manifest render_story.camara). Mar: malla radial centrada bajo la base cuya z se evalua con
D.eta (oleaje.npz, ventana de 160 m con la ola atenuada a 0 en los ultimos 15 m). Rastro rojo: tubo con la polilinea del origen de `base` cada 0.05 s.
Materiales/cielo/mar/espuma: los de escena_stewart.py (aspecto ya aprobado).

  blender -b --factory-startup -P escena_stewart_anim.py -- --datos datos_render --out frames --ini 0 --fin 199 --samples 64
Si el PNG del cuadro ya existe se salta (reanudable).
"""
import argparse
import math
import os
import sys
import time

import bpy
import mathutils
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import escena_stewart as E

ap = argparse.ArgumentParser()
ap.add_argument("--datos", default="datos_render")
ap.add_argument("--out", required=True)
ap.add_argument("--ini", type=int, default=0)
ap.add_argument("--fin", type=int, default=1199)
ap.add_argument("--lista", default=None, help="cuadros separados por coma (en vez de --ini/--fin)")
ap.add_argument("--res", default="1080x1920")
ap.add_argument("--samples", type=int, default=64)
ap.add_argument("--device", default="AUTO")
ap.add_argument("--denoiser", default="OPTIX", help="OPTIX (GPU) o OIDN (CPU)")
ap.add_argument("--rastro3d", action="store_true", help="dibuja el rastro como tubo 3D en Blender (por defecto se dibuja en el post-procesado)")
ap.add_argument("--umbral", type=float, default=0.01, help="umbral de muestreo adaptativo")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

DATOS = a.datos if os.path.isabs(a.datos) else os.path.join(AQUI, a.datos)
OUT = a.out if os.path.isabs(a.out) else os.path.join(AQUI, a.out)
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, DATOS)
from leer_datos import Datos

D = Datos(DATOS)
man = D.manifest
RS = man["render_story"]
FPS, NCUADROS = RS["fps"], RS["n_cuadros"]
CAM = RS["camara"]
RASTRO = RS["rastro"]

# ------------------------------------------------------------------ escena
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
E.configurar_cielo_sol(scene)
mats = {}


def material(nombre):
    if nombre not in mats:
        mats[nombre] = E.crear_material_flotador() if nombre == "plastico_naranja" else E.crear_material_pbr(nombre)
    return mats[nombre]


mallas = {}


def malla_de(g):
    clave = (g["archivo"], g["material"])
    if clave in mallas:
        return mallas[clave]
    antes = set(bpy.data.objects)
    bpy.ops.wm.stl_import(filepath=str(D.ruta_malla(g)))
    o = [x for x in bpy.data.objects if x not in antes][0]
    o.scale = (0.001, 0.001, 0.001)
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(38.0))
    except Exception:
        bpy.ops.object.shade_smooth()
    me = o.data
    bpy.data.objects.remove(o)
    me.materials.clear()
    me.materials.append(material(g["material"]))
    if g["archivo"] == "cohete.stl":                       # nariz, banda y cola rojas (eje z de la malla = eje del cohete)
        me.materials.append(material("rojo"))
        vv = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", vv)
        z = vv.reshape(-1, 3)[:, 2]
        z = (z - z.min()) / (z.max() - z.min())
        for pl in me.polygons:
            tm = float(np.mean([z[i] for i in pl.vertices]))
            pl.material_index = 1 if (tm > 0.86 or tm < 0.17 or 0.50 < tm < 0.55) else 0
    mallas[clave] = me
    return me


OBJ = []
for g in D.geoms:
    o = bpy.data.objects.new(f"{g['cuerpo']}__{g['malla']}", malla_de(g))
    scene.collection.objects.link(o)
    OBJ.append((g, o))
print(f"[INFO] {len(OBJ)} geoms, {len(mallas)} mallas distintas")

# ------------------------------------------------------------------ mar: malla radial centrada bajo la base
VENT, ATEN = man["mar_visual"]["ventana_m"] / 2.0, man["mar_visual"]["atenuacion_borde_m"]
R_MALLA = 400.0                                          # como la escena original: malla fina hasta 400 m (la ola solo existe dentro de la ventana de 160 m)
radios = np.concatenate([np.arange(0.3, 12.0, 0.3), 12.0 * (R_MALLA / 12.0) ** np.linspace(0.0, 1.0, 120)[1:]])
NT = 240
ang = np.linspace(0, 2 * math.pi, NT, endpoint=False)
LX = np.concatenate([[0.0], np.outer(radios, np.cos(ang)).ravel()])
LY = np.concatenate([[0.0], np.outer(radios, np.sin(ang)).ravel()])
LR = np.concatenate([[0.0], np.repeat(radios, NT)])
w_aten = 1.0 - np.clip((LR - (VENT - ATEN)) / ATEN, 0.0, 1.0) ** 2 * (3 - 2 * np.clip((LR - (VENT - ATEN)) / ATEN, 0.0, 1.0))
caras = [(0, 1 + j, 1 + (j + 1) % NT) for j in range(NT)]
for r_ in range(len(radios) - 1):
    b0, b1 = 1 + r_ * NT, 1 + (r_ + 1) * NT
    for j in range(NT):
        jn = (j + 1) % NT
        caras.append((b0 + j, b1 + j, b1 + jn, b0 + jn))
mesh_mar = bpy.data.meshes.new("Mar_Mesh")
mesh_mar.from_pydata(np.column_stack([LX, LY, np.zeros_like(LX)]).tolist(), [], caras)
mesh_mar.polygons.foreach_set("use_smooth", [True] * len(mesh_mar.polygons))
attr_cr = mesh_mar.attributes.new(name="cresta", type='FLOAT', domain='POINT')
mat_mar = E.crear_material_mar()
mesh_mar.materials.append(mat_mar)
scene.collection.objects.link(bpy.data.objects.new("Mar", mesh_mar))
rl = np.array([R_MALLA, 600.0, 1200.0, 2800.0, 6000.0])                   # anillo lejano plano (igual que la escena original)
xl, yl = np.outer(rl, np.cos(ang)).ravel(), np.outer(rl, np.sin(ang)).ravel()
cl = []
for r_ in range(len(rl) - 1):
    for j in range(NT):
        jn = (j + 1) % NT
        cl.append((r_ * NT + j, (r_ + 1) * NT + j, (r_ + 1) * NT + jn, r_ * NT + jn))
mesh_l = bpy.data.meshes.new("Mar_Lejano_Mesh")
mesh_l.from_pydata(np.column_stack([xl, yl, np.zeros_like(xl)]).tolist(), [], cl)
mesh_l.polygons.foreach_set("use_smooth", [True] * len(mesh_l.polygons))
mesh_l.attributes.new(name="cresta", type='FLOAT', domain='POINT').data.foreach_set("value", np.zeros(len(xl), dtype=np.float32))
mesh_l.materials.append(mat_mar)
scene.collection.objects.link(bpy.data.objects.new("Mar_Lejano", mesh_l))
buf = np.zeros(len(LX) * 3, dtype=np.float32)


def actualizar_mar(t, cx, cy):
    wx, wy = cx + LX, cy + LY
    z = D.eta(wx, wy, t) * w_aten
    buf[0::3], buf[1::3], buf[2::3] = wx, wy, z
    mesh_mar.vertices.foreach_set("co", buf)
    attr_cr.data.foreach_set("value", (np.clip((z - 0.35) / 0.75, 0.0, 1.0) ** 2).astype(np.float32))
    mesh_mar.update()


# ------------------------------------------------------------------ rastro rojo (tubo)
TT = np.arange(0.0, D.t[-1] + 1e-9, RASTRO["paso_s"])
PB = np.array([D.pose(RASTRO["cuerpo"], t)[:3, 3] for t in TT])
curva = bpy.data.curves.new("Rastro", "CURVE")
curva.dimensions = '3D'
curva.bevel_depth = RASTRO["ancho_m"] / 2.0
curva.bevel_resolution = 4
curva.use_fill_caps = True
mr = bpy.data.materials.new("MAT_rastro")
mr.use_nodes = True
nt = mr.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (*RASTRO["color_rgb"], 1.0)
em.inputs["Strength"].default_value = 4.0
so = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(em.outputs[0], so.inputs[0])
curva.materials.append(mr)
rastro_o = bpy.data.objects.new("Rastro", curva)
scene.collection.objects.link(rastro_o)
rastro_o.hide_render = not a.rastro3d


def actualizar_rastro(t):
    n = int(t / RASTRO["paso_s"]) + 1
    pts = np.vstack([PB[:n], D.pose(RASTRO["cuerpo"], t)[:3, 3][None, :]]) if t > TT[n - 1] + 1e-9 else PB[:n]
    curva.splines.clear()
    if len(pts) < 2:
        return
    sp = curva.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    sp.points.foreach_set("co", np.column_stack([pts, np.ones(len(pts))]).ravel())


# ------------------------------------------------------------------ camara fija
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = 'VERTICAL'
cam_d.sensor_height = CAM["blender"]["sensor_height_mm"]
cam_d.lens = CAM["blender"]["lens_mm"]
cam_d.clip_start, cam_d.clip_end = 0.1, 20000.0
cam = bpy.data.objects.new("Cam", cam_d)
cam.location = mathutils.Vector(CAM["ojo"])
cam.rotation_euler = (mathutils.Vector(CAM["lookat"]) - cam.location).to_track_quat('-Z', 'Y').to_euler()
scene.collection.objects.link(cam)
scene.camera = cam

# ------------------------------------------------------------------ Cycles
scene.render.engine = 'CYCLES'
scene.cycles.samples = a.samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces, scene.cycles.glossy_bounces, scene.cycles.transmission_bounces, scene.cycles.volume_bounces = 12, 6, 8, 2
if hasattr(scene.cycles, "use_adaptive_sampling"):
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = a.umbral
try:
    scene.cycles.denoiser = {"OIDN": "OPENIMAGEDENOISE"}.get(a.denoiser, a.denoiser)
except Exception:
    pass
scene.render.use_persistent_data = True
disp = "CPU"
if a.device != "CPU":
    try:
        cp = bpy.context.preferences.addons['cycles'].preferences
        for backend in ([a.device] if a.device in ("OPTIX", "CUDA") else ["OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"]):
            try:
                cp.compute_device_type = backend
                cp.refresh_devices() if hasattr(cp, "refresh_devices") else cp.get_devices()
                gpus = [d for d in cp.devices if d.type != 'CPU']
                if gpus:
                    for d in cp.devices:
                        d.use = d.type != 'CPU'
                    scene.cycles.device = 'GPU'
                    disp = f"GPU ({backend}: {', '.join(d.name for d in gpus)})"
                    break
            except Exception:
                continue
    except Exception as e:
        print("[WARN] sin GPU:", e)
print(f"[INFO] Dispositivo Cycles: {disp}")
rx, ry = (int(x) for x in a.res.lower().split("x"))
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = rx, ry, 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
for vt in ("AgX", "Filmic", "Standard"):
    try:
        scene.view_settings.view_transform = vt
        for lk in ('AgX - Punchy', 'Punchy'):
            try:
                scene.view_settings.look = lk
                break
            except TypeError:
                pass
        break
    except Exception:
        continue

cuadros = [int(x) for x in a.lista.split(",")] if a.lista else range(a.ini, min(a.fin, NCUADROS - 1) + 1)
for k in cuadros:
    ruta = os.path.join(OUT, f"f_{k:04d}.png")
    if os.path.exists(ruta):
        continue
    t0 = time.time()
    t = k / FPS
    for g, o in OBJ:
        o.matrix_world = mathutils.Matrix(D.geom_en_el_mundo(g, t).tolist())
    pb = D.pose("base", t)[:3, 3]
    actualizar_mar(t, pb[0], pb[1])
    if a.rastro3d:
        actualizar_rastro(t)
    t1 = time.time()
    scene.render.filepath = ruta
    bpy.ops.render.render(write_still=True)
    print(f"[VIDEO] cuadro {k} (t={t:.2f} s) en {time.time() - t0:.1f} s (python {t1 - t0:.1f} s, render {time.time() - t1:.1f} s)", flush=True)
