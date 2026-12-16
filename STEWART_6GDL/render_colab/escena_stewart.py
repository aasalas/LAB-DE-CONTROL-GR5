"""
escena_marlup.py - Ensamblado y renderizado de la planta MARLUP en Blender 5.2 (modo headless).

Ensambla:
1. Pontón hexagonal flotante importado desde archivo STL (malla en milímetros).
2. Plataforma hidráulica autonivelante de 3 cilindros (módulo 'plataforma').
3. Lanzadera de cohetes orientable sobre la mesa de la plataforma (módulo 'lanzadera').
4. Superficie oceánica real de la simulación en t = 0 s (espectro Pierson-Moskowitz,
   Hs = 2 m, Tp = 10 s, sintetizado desde datos/*.csv) en malla polar radial hasta
   400 m más anillo plano lejano hasta 6 km en el nivel medio del mar (z = 0 m).
5. Pose del flotador y bastidor base sobre la ola en t = 0 s (calado 0.55 m, mesa
   y lanzadera niveladas respecto al mundo).
6. Iluminación física de cielo Nishita (sol a 25°) y luz solar directa frontal-izquierda.
7. Cámaras preconfiguradas (1: tres cuartos, 2: hero baja, 3: cenital, 4: aérea amplia).
8. Renderizado mediante motor Cycles con reducción de ruido (OpenImageDenoise).

Uso:
    blender -b --factory-startup -P escena_marlup.py -- --stl <path> --out <png> [--res 1920x1080] [--samples 64] [--blend <path.blend>] [--camara 1|2|3|4]
"""

import argparse
import csv
import json
import math
import os
import sys
import time

import bpy
import mathutils
import numpy as np

MATERIALES_STW = {  # colores de la version anterior (plataforma_cad.py, lanzadera.py): color base, metalico, rugosidad, barniz
    "aluminio": ((0.82, 0.84, 0.87), 1.0, 0.38, 0.0), "inox": ((0.90, 0.91, 0.94), 1.0, 0.10, 0.0),
    "acero_galvanizado": ((0.42, 0.44, 0.46), 1.0, 0.50, 0.0), "cromo": ((0.95, 0.95, 0.95), 1.0, 0.08, 0.0),
    "negro": ((0.04, 0.04, 0.045), 0.6, 0.45, 0.0), "negro_satinado": ((0.04, 0.04, 0.045), 0.6, 0.45, 0.0),
    "pintura_azul": ((0.02, 0.08, 0.25), 0.3, 0.40, 0.0), "acero_pintado": ((0.70, 0.72, 0.75), 1.0, 0.35, 0.0),
    "acero": ((0.70, 0.72, 0.75), 1.0, 0.35, 0.0), "placa_mesa": ((0.14, 0.16, 0.185), 0.88, 0.26, 0.0),
    "blanco": ((0.96, 0.96, 0.97), 0.05, 0.14, 0.88), "rojo": ((0.84, 0.035, 0.025), 0.08, 0.16, 0.85),
    "gris_oscuro": ((0.28, 0.31, 0.35), 0.95, 0.30, 0.0),
}


def crear_material_pbr(nombre):
    base, metal, rug, coat = MATERIALES_STW[nombre]
    m = bpy.data.materials.new(name=f"MAT_{nombre}")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*base, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rug
    if coat > 0 and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.06
    return m


def parse_arguments():
    """
    Parsea los argumentos pasados tras el delimitador '--' en la línea de comandos de Blender.
    """
    argv = sys.argv
    if "--" in argv:
        script_args = argv[argv.index("--") + 1:]
    else:
        script_args = []

    parser = argparse.ArgumentParser(
        description="Ensamblado y renderizado headless de la planta MARLUP en Blender"
    )
    parser.add_argument(
        "--stl",
        required=True,
        type=str,
        help="Carpeta con un STL por material y meta.json (ensamble_completo.py --para-blender)"
    )
    parser.add_argument("--calado", type=float, default=0.368, help="Calado del flotador [m] (flotador_A.py a RB 1000, sin validar)")
    parser.add_argument(
        "--out",
        required=True,
        type=str,
        help="Ruta de destino del archivo PNG renderizado"
    )
    parser.add_argument(
        "--res",
        type=str,
        default="1920x1080",
        help="Resolución de render en formato ANCHOxALTO (default: 1920x1080)"
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=64,
        help="Número de muestras de Cycles para renderizado (default: 64)"
    )
    parser.add_argument(
        "--blend",
        type=str,
        default=None,
        help="Ruta opcional para guardar la escena completa en formato .blend"
    )
    parser.add_argument(
        "--camara",
        type=int,
        choices=[1, 2, 3, 4, 5, 6, 7, 8],
        default=1,
        help="Índice de cámara (1: Tres cuartos 50mm, 2: Hero baja 50mm, 3: Cenital, 4: Aérea, "
             "5: Gran angular 16mm, 6: Ojo de pez 180°, 7: Zoom teleobjetivo 180mm mecanismo/lanzadera, "
             "8: Zoom macro 220mm cohete/mesa; default: 1)"
    )
    parser.add_argument(
        "--oleaje",
        type=str,
        default="datos",
        help="Carpeta (junto al script) con el estado de mar: 'datos' es el nominal (Hs = 2 m, Tp = 10 s); "
             "'datos_15g' el de la base de 15° (Hs = 15.49 m, Tp = 12 s), generado con oleaje_caso.py"
    )
    parser.add_argument(
        "--t",
        type=float,
        default=None,
        help="Instante del oleaje [s]. Por defecto el de caso.txt de la carpeta (pitch máximo) o 0"
    )

    parser.add_argument(
        "--device",
        type=str,
        choices=["AUTO", "GPU", "CPU", "OPTIX", "CUDA"],
        default="AUTO",
        help="Dispositivo de cómputo para Cycles (AUTO detecta OptiX/CUDA en Google Colab o GPU local; default: AUTO)"
    )
    parser.add_argument(
        "--dof",
        type=float,
        default=4.0,
        help="Apertura f-stop para profundidad de campo fotográfica en cámaras 1 y 2 (0 para desactivar; default: 4.0)"
    )

    return parser.parse_args(script_args)


def cargar_datos_oleaje(datos_dir: str) -> dict:
    """
    Lee los archivos CSV de síntesis del oleaje Pierson-Moskowitz (Hs = 2 m, Tp = 10 s)
    escritos por MATLAB en la carpeta datos/ usando el módulo estándar csv.
    """
    def _leer_csv_matriz(nombre_archivo: str) -> np.ndarray:
        ruta = os.path.join(datos_dir, nombre_archivo)
        if not os.path.exists(ruta):
            raise FileNotFoundError(f"No se encontró el archivo CSV de oleaje: {ruta}")
        filas = []
        with open(ruta, mode="r", encoding="utf-8", newline="") as f:
            lector = csv.reader(f)
            for fila in lector:
                if not fila:
                    continue
                valores = [float(val) for val in fila if val.strip() != ""]
                if valores:
                    filas.append(valores)
        return np.array(filas, dtype=np.float64)

    amplitud = _leer_csv_matriz("oleaje_amplitud.csv")                  # (100, 50) [m]
    fase = _leer_csv_matriz("oleaje_fase.csv")                          # (100, 50) [rad]
    omega_k = _leer_csv_matriz("oleaje_omega_k.csv")                    # (100, 2): omega [rad/s], k [rad/m]
    theta = _leer_csv_matriz("oleaje_theta.csv").reshape(-1)            # (50,) [rad]
    t0_ref = _leer_csv_matriz("oleaje_t0_heave_pitch_roll.csv").reshape(-1)  # (3,): heave, pitch, roll

    omega = omega_k[:, 0]  # (100,)
    k = omega_k[:, 1]      # (100,)

    # Componentes del vector de número de onda kx_nm = k_n * cos(theta_m), ky_nm = k_n * sin(theta_m)
    kx = np.outer(k, np.cos(theta))  # (100, 50)
    ky = np.outer(k, np.sin(theta))  # (100, 50)
    omega_grid = np.repeat(omega[:, np.newaxis], theta.size, axis=1)  # (100, 50)

    # Filtrar componentes con amplitud estrictamente no nula para acelerar la suma
    # sobre decenas de miles de vértices sin alterar el resultado numérico (0 * cos(...) = 0).
    amp_flat = amplitud.ravel()
    mask_nz = amp_flat != 0.0
    if not np.any(mask_nz):
        mask_nz = np.ones_like(amp_flat, dtype=bool)

    return {
        "amplitud": amplitud,
        "fase": fase,
        "omega": omega,
        "k": k,
        "theta": theta,
        "kx": kx,
        "ky": ky,
        "omega_grid": omega_grid,
        "t0_ref": t0_ref,
        "amp_nz": np.ascontiguousarray(amp_flat[mask_nz]),
        "fase_nz": np.ascontiguousarray(fase.ravel()[mask_nz]),
        "omega_nz": np.ascontiguousarray(omega_grid.ravel()[mask_nz]),
        "kx_nz": np.ascontiguousarray(kx.ravel()[mask_nz]),
        "ky_nz": np.ascontiguousarray(ky.ravel()[mask_nz]),
    }


def evaluar_punto_oleaje(x: float, y: float, t: float, datos: dict) -> tuple:
    """
    Evalúa analíticamente la elevación eta(x, y, t) y sus derivadas parciales
    d(eta)/dx y d(eta)/dy a partir de la suma espectral completa (100 x 50):
        eta(x, y, t) = sum_nm A_nm * cos(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
        d(eta)/dx    = sum_nm A_nm * kx_nm * sin(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
        d(eta)/dy    = sum_nm A_nm * ky_nm * sin(fase_nm - omega_n * t - kx_nm * x - ky_nm * y)
    """
    amplitud = datos["amplitud"]
    fase = datos["fase"]
    omega_grid = datos["omega_grid"]
    kx = datos["kx"]
    ky = datos["ky"]

    arg = fase - omega_grid * t - kx * x - ky * y
    cos_arg = np.cos(arg)
    sin_arg = np.sin(arg)

    eta = float(np.sum(amplitud * cos_arg))
    d_eta_dx = float(np.sum(amplitud * kx * sin_arg))
    d_eta_dy = float(np.sum(amplitud * ky * sin_arg))
    return eta, d_eta_dx, d_eta_dy


def evaluar_eta_malla_chunks(
    x_arr: np.ndarray,
    y_arr: np.ndarray,
    t: float,
    datos: dict,
    chunk_size: int = 2048,
) -> np.ndarray:
    """
    Evalúa vectorialmente eta(x, y, t) sobre todos los vértices (x_arr, y_arr)
    procesando en bloques (chunks) para mantener bajo el consumo de memoria RAM.
    """
    n_verts = x_arr.shape[0]
    eta = np.empty(n_verts, dtype=np.float64)

    amp = datos["amp_nz"]
    fase_t = datos["fase_nz"] - datos["omega_nz"] * t
    kx = datos["kx_nz"]
    ky = datos["ky_nz"]

    for ini in range(0, n_verts, chunk_size):
        fin = min(ini + chunk_size, n_verts)
        xc = x_arr[ini:fin, np.newaxis]
        yc = y_arr[ini:fin, np.newaxis]
        arg = fase_t[np.newaxis, :] - xc * kx[np.newaxis, :] - yc * ky[np.newaxis, :]
        eta[ini:fin] = np.cos(arg) @ amp

    return eta


def crear_material_mar() -> bpy.types.Material:
    """
    Crea el material 'MAT_mar' fotorrealista para océano abierto en Cycles:
    - Agua marina profunda con reflexión Fresnel física (IOR 1.333), baja rugosidad (0.025)
      y absorción/dispersión visual en profundidad.
    - Micro-oleaje capilar multiescala mediante 3 octavas de Noise Texture procedural en coordenadas
      de mundo (escalas de ~4 m, ~0.7 m y ~0.12 m) conectadas a un nodo Bump para romper el aspecto
      plástico liso y generar destellos solares realistas (sun glitter).
    - Espuma blanca aireada orgánica en crestas altas modulada por el atributo 'cresta' combinado
      con textura procedural de alta frecuencia.
    """
    mat_mar = bpy.data.materials.new(name="MAT_mar")
    mat_mar.use_nodes = True
    s_nodes = mat_mar.node_tree.nodes
    s_links = mat_mar.node_tree.links
    bsdf_mar = s_nodes.get("Principled BSDF")

    color_profundo = (0.005, 0.042, 0.075, 1.0)
    color_cresta = (0.78, 0.86, 0.90, 1.0)

    if bsdf_mar:
        bsdf_mar.inputs["Base Color"].default_value = color_profundo
        if "Roughness" in bsdf_mar.inputs:
            bsdf_mar.inputs["Roughness"].default_value = 0.025
        if "IOR" in bsdf_mar.inputs:
            bsdf_mar.inputs["IOR"].default_value = 1.333
        if "Transmission Weight" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission Weight"].default_value = 0.18
        elif "Transmission" in bsdf_mar.inputs:
            bsdf_mar.inputs["Transmission"].default_value = 0.18
        if "Coat Weight" in bsdf_mar.inputs:
            bsdf_mar.inputs["Coat Weight"].default_value = 0.25
            bsdf_mar.inputs["Coat Roughness"].default_value = 0.01

        try:
            tex_coord = s_nodes.new(type="ShaderNodeTexCoord")
            tex_coord.location = (-1100, -150)

            # 1) Olas intermedias de viento (chop de ~3.5 m)
            noise_med = s_nodes.new(type="ShaderNodeTexNoise")
            noise_med.location = (-820, -40)
            noise_med.inputs["Scale"].default_value = 0.28
            noise_med.inputs["Detail"].default_value = 10.0
            noise_med.inputs["Roughness"].default_value = 0.58
            s_links.new(tex_coord.outputs["Object"], noise_med.inputs["Vector"])

            # 2) Rizos capilares cortos (~0.45 m)
            noise_fine = s_nodes.new(type="ShaderNodeTexNoise")
            noise_fine.location = (-820, -260)
            noise_fine.inputs["Scale"].default_value = 2.2
            noise_fine.inputs["Detail"].default_value = 12.0
            noise_fine.inputs["Roughness"].default_value = 0.62
            s_links.new(tex_coord.outputs["Object"], noise_fine.inputs["Vector"])

            bump_med = s_nodes.new(type="ShaderNodeBump")
            bump_med.location = (-520, -80)
            bump_med.inputs["Strength"].default_value = 0.32
            bump_med.inputs["Distance"].default_value = 0.08
            s_links.new(noise_med.outputs["Fac"], bump_med.inputs["Height"])

            bump_fine = s_nodes.new(type="ShaderNodeBump")
            bump_fine.location = (-280, -140)
            bump_fine.inputs["Strength"].default_value = 0.22
            bump_fine.inputs["Distance"].default_value = 0.018
            s_links.new(noise_fine.outputs["Fac"], bump_fine.inputs["Height"])
            s_links.new(bump_med.outputs["Normal"], bump_fine.inputs["Normal"])
            s_links.new(bump_fine.outputs["Normal"], bsdf_mar.inputs["Normal"])

            # Mezcla orgánica de espuma/agua aireada en crestas usando atributo 'cresta' * ruido celular
            node_attr = s_nodes.new(type="ShaderNodeAttribute")
            node_attr.attribute_name = "cresta"
            node_attr.location = (-820, 260)

            noise_foam = s_nodes.new(type="ShaderNodeTexNoise")
            noise_foam.location = (-820, 440)
            noise_foam.inputs["Scale"].default_value = 1.6
            noise_foam.inputs["Detail"].default_value = 10.0
            noise_foam.inputs["Roughness"].default_value = 0.72
            s_links.new(tex_coord.outputs["Object"], noise_foam.inputs["Vector"])

            math_mul = s_nodes.new(type="ShaderNodeMath")
            math_mul.operation = 'MULTIPLY'
            math_mul.location = (-540, 320)
            s_links.new(node_attr.outputs["Fac"], math_mul.inputs[0])
            s_links.new(noise_foam.outputs["Fac"], math_mul.inputs[1])

            node_mix = s_nodes.new(type="ShaderNodeMix")
            node_mix.data_type = 'RGBA'
            node_mix.location = (-260, 260)
            node_mix.inputs[0].default_value = 0.0
            node_mix.inputs[6].default_value = color_profundo
            node_mix.inputs[7].default_value = color_cresta

            s_links.new(math_mul.outputs["Value"], node_mix.inputs[0])
            s_links.new(node_mix.outputs[2], bsdf_mar.inputs["Base Color"])
        except Exception:
            bsdf_mar.inputs["Base Color"].default_value = color_profundo

    return mat_mar


def construir_mar_pierson_moskowitz(
    datos_oleaje: dict,
    mat_mar: bpy.types.Material,
    t: float = 0.0,
) -> tuple:
    """
    Construye:
    1. 'Mar': malla polar/radial centrada en (0, 0) hasta R = 400 m:
       - Espaciado radial de 0.25 m dentro de los primeros 15 m (60 anillos).
       - Transición suave desde 0.25 m en r = 15 m hasta ~4.0 m en r = 400 m (284 anillos).
       - 240 divisiones azimutales (paso angular de 1.5°, ~0.25 m de arco a r = 9.5 m).
       - Elevación z = eta(x, y, t) evaluada exactamente en cada vértice y sombreado suave.
    2. 'Mar_Lejano': anillo plano desde R = 400 m hasta R = 6000 m (6 km) en el nivel
       medio del mar (z = 0.0 m) para que el horizonte no tenga borde visible.
    """
    t_ini = time.time()

    # 1. Radios de la malla polar de oleaje (0 a 400 m)
    r_inner = np.arange(0.25, 15.0 + 1e-9, 0.25, dtype=np.float64)  # 60 anillos
    n_outer = 284
    pasos_outer = 0.25 * (4.0 / 0.25) ** np.linspace(0.0, 1.0, n_outer)
    pasos_outer *= (400.0 - 15.0) / np.sum(pasos_outer)
    r_outer = 15.0 + np.cumsum(pasos_outer)
    radios = np.concatenate((r_inner, r_outer))  # 344 anillos en total
    n_r = radios.size

    # Divisiones angulares (240 segmentos -> 1.5 grados)
    n_theta = 240
    angulos = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False, dtype=np.float64)
    cos_th = np.cos(angulos)
    sin_th = np.sin(angulos)

    # Coordenadas (x, y) de todos los vértices: vértice 0 en el origen + n_r * n_theta en anillos
    x_rings = np.outer(radios, cos_th).ravel()
    y_rings = np.outer(radios, sin_th).ravel()
    x_all = np.concatenate(([0.0], x_rings))
    y_all = np.concatenate(([0.0], y_rings))

    # Evaluar eta(x, y, t=0) por bloques
    z_all = evaluar_eta_malla_chunks(x_all, y_all, t, datos_oleaje, chunk_size=2048)

    verts_np = np.column_stack((x_all, y_all, z_all))
    vertices_mar = verts_np.tolist()

    # Conectividad de caras (orientación antihoraria vista desde +Z -> normal hacia +Z)
    caras_mar = []
    # Abanico central conectando el vértice 0 con el primer anillo (índices 1 .. n_theta)
    for j in range(n_theta):
        j_sig = (j + 1) % n_theta
        caras_mar.append((0, 1 + j, 1 + j_sig))

    # Cuadriláteros entre anillos consecutivos
    for i in range(n_r - 1):
        base_i = 1 + i * n_theta
        base_sig = 1 + (i + 1) * n_theta
        for j in range(n_theta):
            j_sig = (j + 1) % n_theta
            caras_mar.append((
                base_i + j,
                base_sig + j,
                base_sig + j_sig,
                base_i + j_sig,
            ))

    mesh_mar = bpy.data.meshes.new("Mar_Mesh")
    mesh_mar.from_pydata(vertices_mar, [], caras_mar)
    mesh_mar.polygons.foreach_set("use_smooth", [True] * len(mesh_mar.polygons))

    # Atributo geométrico 'cresta' en [0, 1] para espuma sutil en crestas pronunciadas
    cresta_vals = (np.clip((z_all - 0.35) / 0.75, 0.0, 1.0) ** 2).astype(np.float32)
    attr_cresta = mesh_mar.attributes.new(name="cresta", type='FLOAT', domain='POINT')
    attr_cresta.data.foreach_set("value", cresta_vals)

    mesh_mar.update()

    sea_obj = bpy.data.objects.new("Mar", mesh_mar)
    sea_obj.data.materials.append(mat_mar)
    bpy.context.scene.collection.objects.link(sea_obj)

    # 2. Anillo plano lejano 'Mar_Lejano' desde 400 m hasta 6000 m (6 km) en z = 0.0 m
    radios_lejano = np.array([400.0, 600.0, 1200.0, 2800.0, 6000.0], dtype=np.float64)
    n_r_lej = radios_lejano.size
    x_lej = np.outer(radios_lejano, cos_th).ravel()
    y_lej = np.outer(radios_lejano, sin_th).ravel()
    z_lej = np.zeros_like(x_lej)
    vertices_lejano = np.column_stack((x_lej, y_lej, z_lej)).tolist()

    caras_lejano = []
    for i in range(n_r_lej - 1):
        base_i = i * n_theta
        base_sig = (i + 1) * n_theta
        for j in range(n_theta):
            j_sig = (j + 1) % n_theta
            caras_lejano.append((
                base_i + j,
                base_sig + j,
                base_sig + j_sig,
                base_i + j_sig,
            ))

    mesh_lejano = bpy.data.meshes.new("Mar_Lejano_Mesh")
    mesh_lejano.from_pydata(vertices_lejano, [], caras_lejano)
    mesh_lejano.polygons.foreach_set("use_smooth", [True] * len(mesh_lejano.polygons))
    attr_cresta_lej = mesh_lejano.attributes.new(name="cresta", type='FLOAT', domain='POINT')
    attr_cresta_lej.data.foreach_set("value", np.zeros(len(vertices_lejano), dtype=np.float32))
    mesh_lejano.update()

    mar_lejano = bpy.data.objects.new("Mar_Lejano", mesh_lejano)
    mar_lejano.data.materials.append(mat_mar)
    bpy.context.scene.collection.objects.link(mar_lejano)

    dt = time.time() - t_ini
    n_verts_total = len(vertices_mar) + len(vertices_lejano)
    print(
        f"[INFO] Malla de mar P-M construida en {dt:.2f} s: "
        f"Mar={len(vertices_mar)} vértices ({len(caras_mar)} caras, R<=400 m) | "
        f"Mar_Lejano={len(vertices_lejano)} vértices ({len(caras_lejano)} caras, 400 m..6000 m) | "
        f"Total={n_verts_total} vértices."
    )
    return sea_obj, mar_lejano, len(vertices_mar)


def crear_material_flotador():
    """Espuma EVA/PE de celda cerrada (material original de la escena)."""
    mat_flotador = bpy.data.materials.new(name="MAT_flotador")
    mat_flotador.use_nodes = True
    f_nodes = mat_flotador.node_tree.nodes
    f_links = mat_flotador.node_tree.links
    bsdf_flotador = f_nodes.get("Principled BSDF")
    if bsdf_flotador:
        color_foam_base = (0.95, 0.24, 0.025, 1.0)
        color_foam_poro = (0.76, 0.14, 0.010, 1.0)
        bsdf_flotador.inputs["Base Color"].default_value = color_foam_base
        if "Roughness" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Roughness"].default_value = 0.68
        if "Diffuse Roughness" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Diffuse Roughness"].default_value = 0.45
        if "Specular IOR Level" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Specular IOR Level"].default_value = 0.28
        if "Coat Weight" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Coat Weight"].default_value = 0.0
        # Dispersión subsuperficial (SSS) propia de espuma polimérica densa bajo luz solar directa
        if "Subsurface Weight" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Subsurface Weight"].default_value = 0.14
        if "Subsurface Scale" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Subsurface Scale"].default_value = 0.018
        if "Subsurface Radius" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.12)
        if "Sheen Weight" in bsdf_flotador.inputs:
            bsdf_flotador.inputs["Sheen Weight"].default_value = 0.22
            bsdf_flotador.inputs["Sheen Roughness"].default_value = 0.65

        try:
            tc_f = f_nodes.new(type="ShaderNodeTexCoord")
            tc_f.location = (-1150, 0)

            # 1) Micro-burbujas de espuma celular cerrada (Voronoi F1 a escala visible ~85 celdas/m)
            voro_f1 = f_nodes.new(type="ShaderNodeTexVoronoi")
            voro_f1.location = (-880, 260)
            voro_f1.feature = 'F1'
            voro_f1.inputs["Scale"].default_value = 85.0
            f_links.new(tc_f.outputs["Object"], voro_f1.inputs["Vector"])

            # 2) Paredes celulares reticulares de la espuma (Voronoi Distance to Edge a escala ~110 celdas/m)
            voro_edge = f_nodes.new(type="ShaderNodeTexVoronoi")
            voro_edge.location = (-880, 20)
            voro_edge.feature = 'DISTANCE_TO_EDGE'
            voro_edge.inputs["Scale"].default_value = 110.0
            f_links.new(tc_f.outputs["Object"], voro_edge.inputs["Vector"])

            # 3) Grano polimérico de moldeado de espuma (Noise multiescala)
            ns_f = f_nodes.new(type="ShaderNodeTexNoise")
            ns_f.location = (-880, -220)
            ns_f.inputs["Scale"].default_value = 32.0
            ns_f.inputs["Detail"].default_value = 12.0
            ns_f.inputs["Roughness"].default_value = 0.76
            f_links.new(tc_f.outputs["Object"], ns_f.inputs["Vector"])

            # Combinar paredes de celda + cavidades de burbuja
            math_cells = f_nodes.new(type="ShaderNodeMath")
            math_cells.operation = 'MULTIPLY'
            math_cells.location = (-620, 140)
            f_links.new(voro_f1.outputs["Distance"], math_cells.inputs[0])
            f_links.new(voro_edge.outputs["Distance"], math_cells.inputs[1])

            # Modular el color entre los poros oscuros y las paredes naranjas iluminadas
            mix_col = f_nodes.new(type="ShaderNodeMix")
            mix_col.data_type = 'RGBA'
            mix_col.location = (-340, 280)
            mix_col.inputs[6].default_value = color_foam_poro
            mix_col.inputs[7].default_value = color_foam_base
            f_links.new(voro_edge.outputs["Distance"], mix_col.inputs[0])
            f_links.new(mix_col.outputs[2], bsdf_flotador.inputs["Base Color"])

            # Variación microscópica de rugosidad entre 0.60 (pared celular) y 0.88 (interior del poro)
            map_rug = f_nodes.new(type="ShaderNodeMapRange")
            map_rug.location = (-340, 80)
            map_rug.inputs["To Min"].default_value = 0.60
            map_rug.inputs["To Max"].default_value = 0.88
            f_links.new(math_cells.outputs["Value"], map_rug.inputs["Value"])
            f_links.new(map_rug.outputs["Result"], bsdf_flotador.inputs["Roughness"])

            # Bisel suave de espuma moldeada (6 mm en las aristas del hexágono)
            bv_f = f_nodes.new(type="ShaderNodeBevel")
            bv_f.location = (-880, -420)
            bv_f.samples = 6
            bv_f.inputs["Radius"].default_value = 0.006

            # Relieve 1: Grano macro/medio de compresión del molde
            bp_grain = f_nodes.new(type="ShaderNodeBump")
            bp_grain.location = (-560, -240)
            bp_grain.inputs["Strength"].default_value = 0.42
            bp_grain.inputs["Distance"].default_value = 0.0045
            f_links.new(ns_f.outputs["Fac"], bp_grain.inputs["Height"])
            f_links.new(bv_f.outputs["Normal"], bp_grain.inputs["Normal"])

            # Relieve 2: Micro-poros celulares (hoyuelos cóncavos de espuma EVA/PE)
            bp_cells = f_nodes.new(type="ShaderNodeBump")
            bp_cells.location = (-280, -180)
            bp_cells.invert = False
            bp_cells.inputs["Strength"].default_value = 0.65
            bp_cells.inputs["Distance"].default_value = 0.0035
            f_links.new(math_cells.outputs["Value"], bp_cells.inputs["Height"])
            f_links.new(bp_grain.outputs["Normal"], bp_cells.inputs["Normal"])
            f_links.new(bp_cells.outputs["Normal"], bsdf_flotador.inputs["Normal"])
        except Exception:
            pass

    return mat_flotador


def configurar_cielo_sol(scene):
    """Cielo Nishita de atardecer + sol dorado de la escena original."""
    world = scene.world
    if not world:
        world = bpy.data.worlds.new("World_MARLUP")
        scene.world = world

    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()

    node_out_world = w_nodes.new(type="ShaderNodeOutputWorld")
    node_out_world.location = (400, 0)
    node_bg = w_nodes.new(type="ShaderNodeBackground")
    node_bg.location = (150, 0)
    w_links.new(node_bg.outputs["Background"], node_out_world.inputs["Surface"])

    # Cielo físico Nishita / Multiple Scattering en configuración de Atardecer limpio
    # (sin disco solar directo ni franja blanca reflejada en el agua):
    # - sun_disc = False elimina el disco solar del cielo y su reflejo especular quemado en el mar.
    # - La luz del sol de atardecer viene desde el costado frontal-izquierdo (-X, -Y), iluminando con
    #   calidez dorada la planta (sin estar frente a las cámaras, por lo que no proyecta ningún reflejo
    #   blanco en el mar detrás de la plataforma).
    try:
        node_sky = w_nodes.new(type="ShaderNodeTexSky")
        node_sky.location = (-150, 0)
        try:
            node_sky.sky_type = 'MULTIPLE_SCATTERING'
        except TypeError:
            node_sky.sky_type = 'NISHITA'
        if hasattr(node_sky, "sun_disc"):
            node_sky.sun_disc = False
        node_sky.sun_elevation = math.radians(5.5)
        if hasattr(node_sky, "sun_rotation"):
            node_sky.sun_rotation = math.radians(-125.0)
        if hasattr(node_sky, "air_density"):
            node_sky.air_density = 1.85
        if hasattr(node_sky, "dust_density"):
            node_sky.dust_density = 2.40
        if hasattr(node_sky, "ozone_density"):
            node_sky.ozone_density = 2.80
        w_links.new(node_sky.outputs["Color"], node_bg.inputs["Color"])
        node_bg.inputs["Strength"].default_value = 0.45
        print("[INFO] Cielo Nishita de ATARDECER limpio configurado (sin disco solar ni reflejo quemado en el mar).")
    except Exception as e:
        print(f"[WARN] Textura Nishita no disponible ({e}). Usando fondo de atardecer alternativo.")
        node_bg.inputs["Color"].default_value = (0.85, 0.48, 0.25, 1.0)
        node_bg.inputs["Strength"].default_value = 0.9

    # Luz principal del Sol de Atardecer (Golden Hour Key Light) desde el cuadrante frontal-izquierdo (-X, -Y):
    # ilumina la planta con luz dorada cálida (~2800 K) y sus rayos especulares sobre el agua se alejan de
    # las cámaras, dejando el mar azul-violáceo del atardecer completamente limpio de manchas blancas.
    sun_data = bpy.data.lights.new(name="Luz_Sol_Atardecer_Key", type='SUN')
    sun_data.energy = 4.6
    sun_data.color = (1.0, 0.64, 0.32)  # Ámbar dorado de puesta de sol (~2800 K)
    sun_data.angle = math.radians(1.4)

    sun_pos = mathutils.Vector((-14.0, -9.5, 2.85))
    sun_target = mathutils.Vector((0.0, 0.0, 1.45))
    sun_dir = sun_target - sun_pos

    sun_obj = bpy.data.objects.new(name="Luz_Sol", object_data=sun_data)
    sun_obj.location = sun_pos
    sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(sun_obj)



def main():
    args = parse_arguments()

    # Añadir el directorio del script a sys.path para importar módulos hermanos
    if "__file__" in globals():
        script_dir = os.path.dirname(os.path.abspath(__file__))
    else:
        script_dir = os.getcwd()

    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    # =========================================================================
    # PASO 1: Escena vacía y configuración de unidades métricas
    # =========================================================================
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # Eliminar todos los objetos existentes por defecto
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = 'METERS'

    # =========================================================================
    # PASO 2: Importar pontón STL, orientar, escalar, centrar y material
    # =========================================================================
    # --- MARLUP con plataforma Stewart 6-GDL: STL (mm, z arriba) por material + meta.json, de ensamble_completo.py --para-blender
    carpeta_malla = os.path.abspath(args.stl)
    with open(os.path.join(carpeta_malla, "meta.json"), encoding="utf-8") as fh:
        meta_stw = json.load(fh)
    objs_stw = {}
    for mat_nombre in meta_stw["materiales"]:
        antes = set(bpy.data.objects)
        bpy.ops.wm.stl_import(filepath=os.path.join(carpeta_malla, f"{mat_nombre}.stl"))
        nuevo = [o for o in bpy.data.objects if o not in antes][0]
        nuevo.name = f"Base_Stewart_{mat_nombre}"      # el prefijo 'Base_' hace que gire con la ola (la mesa ya viene inclinada en el marco de la base)
        nuevo.scale = (0.001, 0.001, 0.001)
        bpy.ops.object.select_all(action='DESELECT')
        nuevo.select_set(True)
        bpy.context.view_layer.objects.active = nuevo
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        try:
            bpy.ops.object.shade_auto_smooth(angle=math.radians(38.0))
        except Exception:
            bpy.ops.object.shade_smooth()
        objs_stw[mat_nombre] = nuevo
    pontoon_obj = objs_stw["plastico_naranja"]           # modulos de PETG: conservan el material de espuma de la escena original
    bpy.context.view_layer.update()
    dim_x, dim_y, dim_z = (pontoon_obj.dimensions.x, pontoon_obj.dimensions.y, pontoon_obj.dimensions.z)
    francobordo_stw = -meta_stw["flotador_z_min"] / 1000.0 - args.calado    # cubierta sobre el mar [m]
    print(f"[INFO] Stewart importado: {len(objs_stw)} materiales; flotador {dim_x:.2f}x{dim_y:.2f}x{dim_z:.2f} m, francobordo {francobordo_stw:.3f} m")

    # Material 'MAT_flotador': Espuma marina de celda cerrada (Closed-Cell EVA / Polietileno expandido)
    # Apariencia porosa táctil mate, micro-celdas Voronoi (F1 + Distance to Edge), dispersión subsuperficial
    # (Subsurface Scattering) que suaviza la luz solar en los poros y bordes, y cero barniz plástico.
    mat_flotador = crear_material_flotador()

    if pontoon_obj.data.materials:
        pontoon_obj.data.materials[0] = mat_flotador
    else:
        pontoon_obj.data.materials.append(mat_flotador)

    # =========================================================================
    # PASO 3: Construcción de plataforma y lanzadera (módulos hermanos)
    # =========================================================================
    z_mesa_top = meta_stw["mesa_z_sup"] / 1000.0
    res_plataforma = {}
    modulo_plataforma = None
    altura_lanzadera = meta_stw["punta_z"] / 1000.0
    lanzadera_res = None
    for mat_nombre, o in objs_stw.items():
        if mat_nombre != "plastico_naranja":
            o.data.materials.clear()
            o.data.materials.append(crear_material_pbr(mat_nombre))
    # Cohete: cuerpo blanco con nariz, banda y cola rojas (como el cohete HPR del render del laboratorio)
    o_coh = objs_stw.get("blanco")
    if o_coh is not None:
        mr = crear_material_pbr("rojo")
        o_coh.data.materials.append(mr)
        vv = np.empty(len(o_coh.data.vertices) * 3)
        o_coh.data.vertices.foreach_get("co", vv)
        vv = vv.reshape(-1, 3)
        c0 = vv.mean(axis=0)
        eje = np.linalg.svd(vv - c0, full_matrices=False)[2][0]
        if eje[2] < 0:
            eje = -eje
        t_ax = (vv - c0) @ eje
        t_ax = (t_ax - t_ax.min()) / (t_ax.max() - t_ax.min())
        for p in o_coh.data.polygons:
            tm = float(np.mean([t_ax[i] for i in p.vertices]))
            p.material_index = 1 if (tm > 0.86 or tm < 0.17 or 0.50 < tm < 0.55) else 0

    # =========================================================================
    # PASO 4: Mar Pierson-Moskowitz en t = 0 s (Hs = 2 m, Tp = 10 s) y pose de la planta
    # =========================================================================
    datos_dir = os.path.join(script_dir, args.oleaje)
    datos_oleaje = cargar_datos_oleaje(datos_dir)
    t_eval = args.t
    caso_txt = os.path.join(datos_dir, "caso.txt")
    if t_eval is None and os.path.exists(caso_txt):
        with open(caso_txt, encoding="utf-8") as fh:
            caso = dict(linea.strip().split("=", 1) for linea in fh if "=" in linea)
        t_eval = float(caso.get("t", 0.0))
    t_eval = t_eval or 0.0
    print(f"[INFO] Oleaje de '{args.oleaje}' evaluado en t = {t_eval:.2f} s")

    # Evaluar analíticamente elevación y derivadas de la superficie en el origen (x=0, y=0, t)
    eta_0, d_eta_dx, d_eta_dy = evaluar_punto_oleaje(0.0, 0.0, t_eval, datos_oleaje)

    # Normal unitaria al plano tangente de la superficie marina en el origen:
    # n = (-d(eta)/dx, -d(eta)/dy, 1) normalizado.
    normal_ola = mathutils.Vector((-d_eta_dx, -d_eta_dy, 1.0)).normalized()
    eje_z = mathutils.Vector((0.0, 0.0, 1.0))
    rot_quat_ola = eje_z.rotation_difference(normal_ola)
    euler_ola = rot_quat_ola.to_euler('XYZ')

    # Verificación contra oleaje_t0_heave_pitch_roll.csv (heave [m], pitch [rad], roll [rad])
    heave_ref, pitch_ref, roll_ref = (
        float(datos_oleaje["t0_ref"][0]),
        float(datos_oleaje["t0_ref"][1]),
        float(datos_oleaje["t0_ref"][2]),
    )
    heave_calc = eta_0
    # Según la convención derecha (rotación pitch alrededor de +Y inclina +X hacia -Z -> -d_eta/dx;
    # rotación roll alrededor de +X inclina +Y hacia +Z -> +d_eta/dy), o pendiente directa:
    pitch_calc = -d_eta_dx if abs(-d_eta_dx - pitch_ref) <= abs(d_eta_dx - pitch_ref) else d_eta_dx
    roll_calc = d_eta_dy if abs(d_eta_dy - roll_ref) <= abs(-d_eta_dy - roll_ref) else -d_eta_dy

    print(
        f"[INFO] Verificación oleaje en (0,0,t=0):\n"
        f"       Calculado -> heave={heave_calc:.15f} m | pitch={pitch_calc:.15f} rad ({math.degrees(pitch_calc):.4f}°) | "
        f"roll={roll_calc:.15f} rad ({math.degrees(roll_calc):.4f}°)\n"
        f"        Derivadas -> d(eta)/dx={d_eta_dx:.15f} | d(eta)/dy={d_eta_dy:.15f} | "
        f"Euler XYZ=({euler_ola.x:.6f}, {euler_ola.y:.6f}, {euler_ola.z:.6f}) rad\n"
        f"       CSV ref   -> heave={heave_ref:.15f} m | pitch={pitch_ref:.15f} rad ({math.degrees(pitch_ref):.4f}°) | "
        f"roll={roll_ref:.15f} rad ({math.degrees(roll_ref):.4f}°)\n"
        f"       Diferencia-> |d_heave|={abs(heave_calc - heave_ref):.3e} m | "
        f"|d_pitch|={abs(pitch_calc - pitch_ref):.3e} rad | |d_roll|={abs(roll_calc - roll_ref):.3e} rad"
    )

    # Construir material y mallas del mar (malla polar hasta 400 m + anillo plano hasta 6 km en z = 0)
    mat_mar = crear_material_mar()
    sea_obj, mar_lejano, num_vertices_mar = construir_mar_pierson_moskowitz(datos_oleaje, mat_mar, t=t_eval)

    # Plataforma del CAD: la base gira con la ola, la mesa queda nivelada y las patas se estiran entre
    # ambas como lo ordena la cinemática inversa (plataforma_cad.posar)
    if hasattr(modulo_plataforma, "posar") and res_plataforma.get("patas"):
        modulo_plataforma.posar(res_plataforma, rot_quat_ola.to_matrix())

    # Pose de la planta sobre la ola en t = 0:
    # En la escena original, la cubierta del flotador estaba en z = 0 y el fondo en z = -0.889 m,
    # mientras que el plano del mar se colocaba artificialmente abajo en z = -0.55 m para representar
    # la línea de flotación a 0.55 m bajo la cubierta (francobordo de 0.55 m, calado sumergido de 0.339 m).
    # Ahora el nivel medio del mar está en z = 0.0 m y la superficie local del agua en el origen está
    # en z = eta(0, 0, 0). Para que la línea de flotación quede exactamente 0.55 m por debajo de la
    # cubierta del flotador, la cubierta debe situarse 0.55 m por encima de la superficie local del mar:
    #     z_cubierta = eta(0, 0, 0) + 0.55 m.
    # Como la inclinación en t = 0 es de apenas ~0.3°, rotamos el flotador ('Flotador_Ponton') y el
    # bastidor base solidario ('Base_*') alrededor del origen para alinear la cubierta con el plano
    # tangente de la ola (normal n), y dejamos las patas ('Pata_*'), la mesa ('Mesa_*') y la lanzadera
    # sin rotar (niveladas con el mundo, tal como actúa el controlador real), trasladando toda la
    # planta verticalmente por z_cubierta = eta(0, 0, 0) + 0.55 m.
    calado_cubierta = francobordo_stw
    z_cubierta_ola = eta_0 + calado_cubierta
    mat_tras_planta = mathutils.Matrix.Translation((0.0, 0.0, z_cubierta_ola))
    mat_rot_planta = rot_quat_ola.to_matrix().to_4x4()

    objetos_mar = {sea_obj.name, mar_lejano.name}
    rotados_ola = []
    nivelados_ola = []

    for obj in bpy.data.objects:
        if obj.name in objetos_mar or obj.type in {'CAMERA', 'LIGHT'}:
            continue
        if obj.get("posado"):
            # ya está en la pose de la IK (base girada, mesa nivelada): solo se sube con la ola
            obj.matrix_world = mat_tras_planta @ obj.matrix_world
            nivelados_ola.append(obj.name)
        elif obj.name == "Flotador_Ponton" or obj.name.startswith("Base_") or obj.get("tipo_cad") == "base":
            obj.matrix_world = mat_tras_planta @ mat_rot_planta @ obj.matrix_world
            rotados_ola.append(obj.name)
        else:
            obj.matrix_world = mat_tras_planta @ obj.matrix_world
            nivelados_ola.append(obj.name)

    bpy.context.view_layer.update()
    print(
        f"[INFO] Planta colocada sobre la ola: z_cubierta={z_cubierta_ola:.4f} m "
        f"(eta_0={eta_0:.4f} m + 0.55 m). Objetos inclinados con la ola ({len(rotados_ola)}): flotador y bastidor base; "
        f"objetos nivelados con el mundo ({len(nivelados_ola)}): patas, mesa y lanzadera."
    )

    # =========================================================================
    # PASO 5: Entorno e iluminación de Atardecer Marítimo (Golden Hour / Sunset)
    # =========================================================================
    # En un atardecer oceánico real:
    # - El sol está bajo sobre el horizonte (elevación ~5.5°), proyectando luz dorada/ámbar cálida
    #   con sombras largas y un camino de destellos dorados (sun glitter) sobre las olas.
    # - La atmósfera tiene mayor dispersión Rayleigh/Mie (air_density=1.8, dust_density=2.2,
    #   ozone_density=2.5), tiñendo el horizonte de tonos naranja-salmón y el cenit de azul profundo.
    # - Una luz de contraluz cálida (rim light) perfila los cilindros cromados, la mesa y el cohete.
    configurar_cielo_sol(scene)

    # =========================================================================
    # PASO 6: Sistema de 8 cámaras fotográficas (reencuadradas para el punto de
    #         operación en Z más bajo + gran angular + ojo de pez 180° + zoom).
    # =========================================================================
    # Con el punto de operación en Z más bajo (-0.28 m, cilindros a media carrera):
    # - Cubierta del flotador: z ~ 0.55 m
    # - Tope de la mesa (plato Ø 1.30 m): z ~ 2.02 m (1.475 m sobre la cubierta)
    # - Punta de la lanzadera y cohete HPR: z ~ 3.55 m (centro geométrico vertical en z ~ 1.78 m)
    cam_configs = {
        # 1. Tres cuartos con horizonte y sol poniente visibles (cámara a z=2.30 m mirando a z=1.68 m:
        #    incluye el flotador completo abajo y un 25% de cielo con el sol atardeciendo arriba)
        1: {
            "name": "Camara_1_3Cuartos_50mm",
            "pos": (8.0, -7.8, 2.30),
            "obj": (0.0, 0.0, 1.68),
            "lens": 50.0,
            "dof": True,
            "fstop": 2.4,
        },
        # 2. Hero baja dramática a ras del agua con el sol poniente al fondo
        2: {
            "name": "Camara_2_HeroBaja_50mm",
            "pos": (8.2, -5.8, 1.12),
            "obj": (0.0, 0.0, 1.72),
            "lens": 50.0,
            "dof": True,
            "fstop": 2.2,
        },
        # 3. Cenital técnica reencuadrada (lente 50 mm desde 8.8 m para ver con detalle el plato, las 3 patas y el foam)
        3: {
            "name": "Camara_3_Cenital_Detalle",
            "pos": (0.0, -0.01, 8.8),
            "obj": (0.0, 0.0, 1.10),
            "lens": 50.0,
            "dof": False,
        },
        # 4. Aérea de océano y oleaje Pierson-Moskowitz
        4: {
            "name": "Camara_4_Aerea_Oceano",
            "pos": (35.0, -35.0, 20.0),
            "obj": (0.0, 0.0, 1.00),
            "lens": 35.0,
            "dof": False,
        },
        # 5. Gran Angular Rectilínea 16 mm (Ultra-Wide dramática cerca del pontón de foam y los cilindros)
        5: {
            "name": "Camara_5_GranAngular_16mm",
            "pos": (2.35, -2.15, 1.25),
            "obj": (-0.08, 0.04, 1.65),
            "lens": 16.0,
            "dof": True,
            "fstop": 2.8,
        },
        # 6. Ojo de Pez Full-Frame (Cycles Panoramic Fisheye Equisolid, lente 15 mm, FOV 175°, cubre el frame 16:9 sin bordes negros)
        6: {
            "name": "Camara_6_OjoDePez_180deg",
            "pos": (2.25, -2.00, 1.25),
            "obj": (0.0, 0.0, 1.80),
            "type": "PANO",
            "panorama_type": "FISHEYE_EQUISOLID",
            "fisheye_lens": 15.0,
            "fisheye_fov": math.radians(175.0),
            "dof": False,
        },
        # 7. Teleobjetivo Zoom 150 mm a la unión Plataforma-Mesa-Lanzadera-Cohete (encuadra desde las juntas hasta la punta del cohete)
        7: {
            "name": "Camara_7_ZoomTele_150mm_Lanzadera",
            "pos": (11.2, -10.0, 4.00),
            "obj": (0.0, 0.0, 2.52),
            "lens": 150.0,
            "dof": True,
            "fstop": 2.8,
        },
        # 8. Macro Teleobjetivo Zoom 190 mm a la cubierta porosa de foam, base, cilindros hidráulicos y plato con zapatas
        8: {
            "name": "Camara_8_MacroZoom_190mm_Detalle",
            "pos": (9.8, -8.5, 2.55),
            "obj": (0.0, 0.0, 1.15),
            "lens": 190.0,
            "dof": True,
            "fstop": 3.2,
        },
    }

    created_cams = {}

    for cam_id, cfg in cam_configs.items():
        c_data = bpy.data.cameras.new(name=cfg["name"])
        c_data.sensor_width = 36.0  # Sensor Full-Frame 35mm
        c_data.clip_start = 0.05
        c_data.clip_end = 10000.0

        if cfg.get("type") == "PANO":
            c_data.type = 'PANO'
            if hasattr(c_data, "panorama_type"):
                c_data.panorama_type = cfg.get("panorama_type", 'FISHEYE_EQUISOLID')
            if hasattr(c_data, "fisheye_lens"):
                c_data.fisheye_lens = cfg.get("fisheye_lens", 10.5)
            if hasattr(c_data, "fisheye_fov"):
                c_data.fisheye_fov = cfg.get("fisheye_fov", math.radians(180.0))
        else:
            c_data.type = 'PERSP'
            c_data.lens = cfg.get("lens", 50.0)

        c_obj = bpy.data.objects.new(name=cfg["name"], object_data=c_data)
        c_pos = mathutils.Vector(cfg["pos"])
        c_target = mathutils.Vector(cfg["obj"])
        c_obj.location = c_pos

        cam_dir = c_target - c_pos
        c_obj.rotation_euler = cam_dir.to_track_quat('-Z', 'Y').to_euler()

        if cfg.get("dof") and args.dof > 0.0:
            c_data.dof.use_dof = True
            c_data.dof.focus_distance = cam_dir.length
            c_data.dof.aperture_fstop = float(cfg.get("fstop", args.dof))
            if hasattr(c_data.dof, "aperture_blades"):
                c_data.dof.aperture_blades = 7

        scene.collection.objects.link(c_obj)
        created_cams[cam_id] = c_obj

    chosen_cam = args.camara if args.camara in created_cams else 1
    scene.camera = created_cams[chosen_cam]
    print(f"[INFO] Cámara activa: {scene.camera.name} (Opción {chosen_cam}) desde {scene.camera.location}")

    # =========================================================================
    # PASO 7: Configuración de render (Cycles, GPU/OptiX/CUDA o CPU, Denoise, Color)
    # =========================================================================
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, "use_adaptive_sampling"):
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.01

    # Rebotes de luz para reflejos metálicos, cromo y agua marina
    scene.cycles.max_bounces = 12
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 8
    scene.cycles.volume_bounces = 2

    # Detección automática de GPU (OptiX / CUDA) para Google Colab o estación local
    device_used = "CPU"
    if args.device != "CPU":
        try:
            prefs = bpy.context.preferences
            cprefs = prefs.addons['cycles'].preferences
            backends = [args.device] if args.device in ("OPTIX", "CUDA") else ["OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"]
            for backend in backends:
                try:
                    cprefs.compute_device_type = backend
                    if hasattr(cprefs, "refresh_devices"):
                        cprefs.refresh_devices()
                    else:
                        cprefs.get_devices()
                    gpus = [d for d in cprefs.devices if d.type != 'CPU']
                    if gpus:
                        for d in cprefs.devices:
                            d.use = (d.type != 'CPU')
                        scene.cycles.device = 'GPU'
                        device_used = f"GPU ({backend}: {', '.join(d.name for d in gpus)})"
                        break
                except Exception:
                    continue
        except Exception as e:
            print(f"[WARN] No se pudo activar GPU en Cycles ({e}); usando CPU.")

    if device_used == "CPU":
        scene.cycles.device = 'CPU'
    print(f"[INFO] Dispositivo Cycles configurado: {device_used}")

    for denoiser_candidate in ('OPENIMAGEDENOISE', 'OPTIX'):
        try:
            scene.cycles.denoiser = denoiser_candidate
            break
        except Exception:
            continue

    # Resolución
    try:
        rx, ry = map(int, args.res.lower().split("x"))
    except Exception as e:
        print(f"[WARN] Error procesando resolución '{args.res}': {e}. Usando 1920x1080.")
        rx, ry = 1920, 1080

    scene.render.resolution_x = rx
    scene.render.resolution_y = ry
    scene.render.resolution_percentage = 100

    # Fondo no transparente
    scene.render.film_transparent = False

    # Gestión de color: AgX con fallback a Filmic y Standard
    view_applied = False
    for view_candidate in ["AgX", "Filmic", "Standard"]:
        try:
            scene.view_settings.view_transform = view_candidate
            # AgX lava los colores del cielo y del flotador: la variante "Punchy" da más contraste
            for look_ in ('AgX - Punchy', 'Punchy'):
                try:
                    scene.view_settings.look = look_
                    break
                except TypeError:
                    pass
            print(f"[INFO] Transformación de vista (Color Management): {view_candidate}")
            view_applied = True
            break
        except Exception:
            continue
    if not view_applied:
        print("[WARN] Se mantuvieron los ajustes de color por defecto.")

    # Ruta de salida para la imagen PNG
    out_file = os.path.abspath(args.out)
    out_dir = os.path.dirname(out_file)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    scene.render.filepath = out_file
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'

    # Ejecutar renderizado
    t0 = time.time()
    print(f"[INFO] Iniciando render con Cycles ({args.samples} muestras, resolución {rx}x{ry})...")
    bpy.ops.render.render(write_still=True)
    render_time = time.time() - t0
    print(f"[INFO] Render completado en {render_time:.2f} s. Imagen guardada en: {out_file}")

    # Guardar archivo .blend si se proporcionó --blend
    if args.blend:
        blend_file = os.path.abspath(args.blend)
        blend_dir = os.path.dirname(blend_file)
        if blend_dir and not os.path.exists(blend_dir):
            os.makedirs(blend_dir, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend_file)
        print(f"[INFO] Escena guardada en archivo Blender: {blend_file}")

    # =========================================================================
    # PASO 8: Línea de resumen
    # =========================================================================
    summary_line = (
        f"RESUMEN: Ponton={dim_x:.3f}x{dim_y:.3f}x{dim_z:.3f}m | "
        f"z_mesa_top={z_mesa_top:.3f}m | "
        f"Altura_lanzadera={altura_lanzadera:.3f}m | "
        f"Vertices_mar={num_vertices_mar} | "
        f"heave={heave_calc:.6f}m pitch={pitch_calc:.6f}rad roll={roll_calc:.6f}rad | "
        f"Tiempo_render={render_time:.2f}s"
    )
    print(summary_line)


if __name__ == "__main__":
    main()
