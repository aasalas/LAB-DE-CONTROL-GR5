"""
Guarda lo necesario para volver a renderizar una simulacion de simular_stewart.py (p. ej. en Blender/Cycles en Colab) SIN volver a simular.

Carpeta datos_render/ (y datos_render_stewart.zip, listo para subir a Colab):
    manifest.json     unidades, cuerpos, donde va cada malla dentro de su cuerpo, materiales, oleaje, camara, flotador, notas
    trayectoria.npz   t (N,), cuerpos (B,), xpos (N,B,3) [m], xquat (N,B,4) [w x y z]   -- pose de CADA cuerpo movil cada 10 ms
    senales.npz       lo que muestra el panel del video: angulos de base y mesa, carrera, mando, fuerza, eta, heave, deriva (nombres en `columnas`)
    oleaje.npz        las 24 componentes del oleaje (a, w, k, cx, cy, fase) + rampa: eta(x, y, t) exacta en cualquier punto
    mallas/*.stl      las mallas (mm, el origen de cada una es el de su cuerpo; ver manifest["geoms"])
    leer_datos.py     lector sin dependencias raras (numpy): poses interpoladas (slerp), geoms en el mundo, eta(x, y, t); `python leer_datos.py` lo comprueba

Para dibujar el cuadro en t: por cada geom del manifest, T_mundo = pose(cuerpo, t) @ T_local(geom), con la malla en mm (x 0.001).
"""

import json
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial.transform import Rotation

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))  # acabados.py vive en la carpeta del diseno

import acabados

COLUMNAS = (
    ["t", "base_roll", "base_pitch", "mesa_roll", "mesa_pitch"]
    + [f"x{i}" for i in range(1, 7)]
    + [f"x_ref{i}" for i in range(1, 7)]
    + [f"u{i}" for i in range(1, 7)]
    + [f"F{i}" for i in range(1, 7)]
    + ["apertura_lazos", "base_z", "eta", "V_sumergido", "base_x", "base_y"]
)


def _vec(txt, n, defecto):
    return [float(v) for v in txt.split()] if txt else list(defecto)


def geoms_de_malla(xml_texto):
    """[{cuerpo, malla, material, pos [m], quat [w x y z]}] de todos los geoms de malla del XML y {nombre de malla: archivo}."""
    raiz = ET.fromstring(xml_texto)
    archivos = {e.get("name"): e.get("file") for e in raiz.iter("mesh") if e.get("file")}
    out = []

    def recorre(elem, cuerpo):
        for hijo in elem:
            if hijo.tag == "body":
                recorre(hijo, hijo.get("name"))
            elif hijo.tag == "geom" and hijo.get("type") == "mesh":
                out.append(
                    {
                        "cuerpo": cuerpo,
                        "malla": hijo.get("mesh"),
                        "material": hijo.get("material"),
                        "pos": _vec(hijo.get("pos"), 3, (0, 0, 0)),
                        "quat": _vec(hijo.get("quat"), 4, (1, 0, 0, 0)),
                    }
                )

    recorre(raiz.find("worldbody"), "mundo")
    return out, archivos


def verificar_geoms(m, d, geoms, archivos, carpeta_mallas):
    """Reconstruye cada geom en el mundo con (pose del cuerpo) x (pos, quat del manifest) x (STL en mm) y lo compara con MuJoCo.
    Los geoms de un mismo cuerpo se emparejan por orden (hay 6 anclajes con la misma malla en `base` y en `mesa`).
    Devuelve el peor error de la caja envolvente [m]."""
    from collections import defaultdict

    import mujoco

    mujoco.mj_kinematics(m, d)
    orden, cont = defaultdict(list), defaultdict(int)
    for i in range(m.ngeom):
        if m.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH:
            orden[m.geom_bodyid[i]].append(i)
    peor = 0.0
    for g in geoms:
        if g["cuerpo"] == "mundo":
            continue
        b = m.body(g["cuerpo"]).id
        gid = orden[b][cont[b]]
        cont[b] += 1
        assert m.geom_dataid[gid] == m.mesh(g["malla"]).id, g
        Rb = Rotation.from_quat(np.roll(d.xquat[b], -1)).as_matrix()
        Rg = Rotation.from_quat(np.roll(g["quat"], -1)).as_matrix()
        V = trimesh.load(carpeta_mallas / archivos[g["malla"]]).vertices * 1e-3
        mio = (V @ Rg.T + g["pos"]) @ Rb.T + d.xpos[b]
        mid = m.geom_dataid[gid]
        va, nv = m.mesh_vertadr[mid], m.mesh_vertnum[mid]
        suyo = m.mesh_vert[va : va + nv] @ d.geom_xmat[gid].reshape(3, 3).T + d.geom_xpos[gid]
        peor = max(peor, float(np.abs(mio.min(0) - suyo.min(0)).max()), float(np.abs(mio.max(0) - suyo.max(0)).max()))
    return peor


def reverificar(salida=None):
    """Recalcula la verificacion del manifest con el XML flotante en una pose de prueba (base girada 4/-6/10 grados) y rehace el zip."""
    import mujoco

    salida = Path(salida or AQUI / "datos_render")
    xml_ruta = AQUI / "stewart_6gdl_flotante.xml"
    m = mujoco.MjModel.from_xml_path(str(xml_ruta))
    d = mujoco.MjData(m)
    q0 = m.jnt_qposadr[m.joint("base").id] + 3
    d.qpos[q0 : q0 + 4] = np.roll(Rotation.from_euler("xyz", [4, -6, 10], degrees=True).as_quat(), 1)
    geoms, archivos = geoms_de_malla(xml_ruta.read_text(encoding="utf-8"))
    err = verificar_geoms(m, d, geoms, archivos, salida / "mallas")
    ruta = salida / "manifest.json"
    man = json.loads(ruta.read_text(encoding="utf-8"))
    man["verificacion"]["error_max_caja_envolvente_m"] = err
    man["verificacion"]["pose_de_prueba"] = (
        "base girada 4/-6/10 grados (xyz); las 73 mallas reconstruidas contra geom_xpos/geom_xmat de MuJoCo"
    )
    ruta.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding="utf-8")
    ruta_zip = _zip(salida)
    return err, ruta_zip


def _zip(salida):
    ruta_zip = salida.parent / "datos_render_stewart.zip"
    with zipfile.ZipFile(ruta_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(salida.rglob("*")):
            if f.is_file():
                z.write(f, Path("datos_render") / f.relative_to(salida))
    return ruta_zip


def _especificacion_story(
    nombres, pos_hist, t_hist, ancho=1080, alto=1920, fps=30, fov_v=35.0, elev=-6.0, azim=135.0, margen=1.12
):
    """Formato historia de Instagram (9:16): camara FIJA que encuadra todo MARLUP durante TODA la simulacion + rastro rojo de la base.
    El encuadre sale de la trayectoria real: caja de la base (deriva y heave) mas el tamano del conjunto (flotador 3.1 m de ancho, 0.68 m bajo la
    base, punta del riel a 2.99 m sobre ella)."""
    base = np.asarray(pos_hist, float)[:, nombres.index("base"), :]
    z_bajo, z_alto, semi = -0.683, 2.99, 1.55
    lo = base.min(0) + [-semi, -semi, z_bajo]
    hi = base.max(0) + [semi, semi, z_alto]
    centro = (lo + hi) / 2
    f = np.array(
        [
            np.cos(np.radians(elev)) * np.cos(np.radians(azim)),
            np.cos(np.radians(elev)) * np.sin(np.radians(azim)),
            np.sin(np.radians(elev)),
        ]
    )
    # ancho y alto que la caja ocupa vista desde la camara (proyeccion ortografica en el plano de la imagen)
    der = np.cross(f, [0, 0, 1.0])
    der /= np.linalg.norm(der)
    arriba = np.cross(der, f)
    esq = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - centro
    w, h = 2 * np.abs(esq @ der).max(), 2 * np.abs(esq @ arriba).max()
    tan_v = np.tan(np.radians(fov_v) / 2)
    tan_h = tan_v * ancho / alto
    dist = margen * max(h / 2 / tan_v, w / 2 / tan_h)
    return {
        "formato": "historia de Instagram, vertical 9:16",
        "resolucion": [ancho, alto],
        "fps": fps,
        "n_cuadros": round((t_hist[-1] - t_hist[0]) * fps),
        "camara": {
            "tipo": "FIJA (no se mueve en todo el video)",
            "lookat": centro.tolist(),
            "ojo": (centro - dist * f).tolist(),
            "distancia_m": float(dist),
            "azimut_deg": azim,
            "elevacion_deg": elev,
            "fov_vertical_deg": fov_v,
            "blender": {
                "sensor_fit": "VERTICAL",
                "sensor_height_mm": 36.0,
                "lens_mm": float(18.0 / tan_v),
                "nota": "Blender: camera.data.sensor_fit='VERTICAL'; lens = 18/tan(fov_v/2); apuntar con track-to o con la matriz look-at",
            },
            "caja_que_encuadra_m": {"min": lo.tolist(), "max": hi.tolist()},
        },
        "rastro": {
            "cuerpo": "base",
            "punto_local": [0, 0, 0],
            "paso_s": 0.05,
            "color_rgb": [0.95, 0.05, 0.05],
            "ancho_m": 0.05,
            "material": "emision roja (Emission strength ~4) para que se lea sobre el mar",
            "crece_con_el_tiempo": True,
            "nota": "polilinea de la posicion del origen de `base` (trayectoria.npz) cada 0.05 s, desde t = 0 hasta el cuadro actual; "
            "en MuJoCo es el rastro rojo de rastro_marlup.py",
        },
        "hud_opcional": "panel con t, eta, roll/pitch de base y mesa (senales.npz); no es obligatorio en el render",
    }


def guardar(m, d, xml_texto, ola, a, log, t_hist, pos_hist, quat_hist, ids, camara, carpeta_mallas, hid=None, salida=None):
    salida = Path(salida or AQUI / "datos_render")
    if salida.exists():
        shutil.rmtree(salida)
    (salida / "mallas").mkdir(parents=True)
    geoms, archivos = geoms_de_malla(xml_texto)
    for f in sorted({archivos[g["malla"]] for g in geoms}):
        shutil.copyfile(carpeta_mallas / f, salida / "mallas" / f)
    error = verificar_geoms(m, d, geoms, archivos, carpeta_mallas)

    nombres = [m.body(i).name for i in ids]
    np.savez_compressed(
        salida / "trayectoria.npz",
        t=np.asarray(t_hist, np.float64),
        cuerpos=np.array(nombres),
        xpos=np.asarray(pos_hist, np.float32),
        xquat=np.asarray(quat_hist, np.float32),
    )
    L = np.asarray(log)
    np.savez_compressed(salida / "senales.npz", columnas=np.array(COLUMNAS), datos=L.astype(np.float32))
    np.savez_compressed(
        salida / "oleaje.npz",
        a=ola.a,
        w=ola.w,
        k=ola.k,
        cx=ola.cx,
        cy=ola.cy,
        fase=ola.fase,
        rampa=ola.rampa,
        hs=ola.hs,
        tp=ola.tp,
        direccion=ola.direccion,
    )
    mats = sorted({g["material"] for g in geoms})
    manifest = {
        "version": 1,
        "descripcion": "Stewart 6-GDL de MARLUP sobre base flotante con oleaje (MuJoCo), IK + 6 PI. Generado por simular_stewart.py",
        "unidades": {
            "posicion": "m",
            "tiempo": "s",
            "cuaternion": "w x y z",
            "mallas": "mm (multiplicar por 0.001)",
            "ejes": "x, y horizontales, z arriba",
        },
        "simulacion": {
            "duracion_s": float(t_hist[-1]),
            "paso_datos_s": float(t_hist[1] - t_hist[0]),
            "n_pasos": len(t_hist),
            "timestep_mujoco_s": m.opt.timestep,
            "fps_video_original": a.fps,
        },
        "cuerpos": nombres,
        "geoms": [{**g, "archivo": archivos[g["malla"]]} for g in geoms],
        "materiales": {k: acabados.MATERIALES[k] for k in mats},
        "oleaje": {
            "hs": ola.hs,
            "tp": ola.tp,
            "direccion_deg": ola.direccion,
            "rampa_s": ola.rampa,
            "n_componentes": len(ola.a),
            "formula": "eta(x,y,t) = min(1, t/rampa) * sum_i a_i cos(k_i (x cx_i + y cy_i) - w_i t + fase_i)  (agua profunda, k = w^2/g)",
            "nota": "el video de MuJoCo dibuja una ventana de 160 m que sigue a la base (salta de 0.25 m en 0.25 m) con la ola atenuada a 0 en los "
            "ultimos 15 m; para un render basta evaluar eta alrededor de la base",
        },
        "mar_visual": {
            "estilo": a.estilo_mar,
            "cielo": a.cielo,
            "curvas_de_nivel_cada_m": 0.25,
            "eta_saturacion_m": 1.0,
            "ventana_m": 160.0,
            "atenuacion_borde_m": 15.0,
        },
        "flotador": {
            "z_equilibrio_base_m": float(hid.z_eq) if hid else None,
            "calado_m": float(hid.calado) if hid else None,
            "GM_m": float(hid.GM) if hid else None,
            "nota": "flotador SIN validar (GM 1.4 m contra 0.12 m de v1)",
        },
        "camara_video": camara,
        "render_story": _especificacion_story(nombres, pos_hist, t_hist),
        "senales": {
            "archivo": "senales.npz",
            "columnas": list(COLUMNAS),
            "periodo_s": 0.01,
            "notas": "angulos en rad; x, x_ref en m (carrera desde el retraido, 0..0.45); u adimensional; F en N",
        },
        "verificacion": {
            "error_max_caja_envolvente_m": error,
            "que": "pose(cuerpo) x (pos, quat) del manifest x STL(mm) reconstruye cada geom como MuJoCo, a esa precision",
        },
        "notas": [
            "La base (`base`) lleva el anillo, el flotador y los 6 anclajes inferiores; `mesa` lleva la placa, el riel y el cohete.",
            "El rastro rojo del video es la polilinea de la posicion de `base` cada 0.05 s.",
            "Los geoms del cuerpo `base` y de las patas ya estan expresados en el marco de su cuerpo: no hace falta ninguna otra transformacion.",
        ],
    }
    (salida / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(AQUI / "leer_datos_render.py", salida / "leer_datos.py")
    return salida, _zip(salida), error


if __name__ == "__main__":
    e, z = reverificar()
    print(f"verificacion rehecha: error max {e * 1e3:.4f} mm; zip {z} ({z.stat().st_size / 1e6:.1f} MB)")
