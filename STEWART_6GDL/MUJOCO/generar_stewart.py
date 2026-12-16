"""
Genera el modelo MJCF de la plataforma Stewart 6-GDL de MARLUP para MuJoCo (>= 3.0), con las mallas del propio diseno.

Misma idea que MODELOS/MUJOCO/generar_marlup.py de la lab de control: este script es la FUENTE DE VERDAD y stewart_6gdl.xml no se
edita a mano. Usa ensamblador_pata.py (el ensamble exacto por restricciones) para colocar las 12 juntas universales, asi que el
modelo arranca en la pose neutra del ensamble (ensamble_completo.py) con error 0.

Cadena de cada pata (6 iguales; U = cardan de 2 pasadores A1, A2 del CAD, P = pistón Rexroth CDH1 40/28):
    mundo --anclaje_base (fijo)-- U(A1)--> cruz_b{i} --U(A2)--> cuerpo{i} --P (slide z)--> vastago{i}
          --spin (hinge z)--> --U(A2)--> cruz_t{i} ==U(A1) cerrada con 2 `connect` separados a lo largo de A1==> mesa
El giro libre del vastago sobre el eje de la pata (spin) hace falta: con cardan en los dos extremos y un pistón que no gira, las 6 patas
sobrerrestringen la mesa (6 + 6 x 1 restricciones). Con el giro, el mecanismo tiene exactamente 6 GDL (36 coordenadas - 30 de cierre).

Marco del mundo: el del ensamble (z = 0 en la cara inferior del anillo, +z arriba), en metros. La mesa es un cuerpo libre (6 GDL)
con origen en el pivote (centro de los centros de junta de la mesa), que es donde queda el CM del cohete.

Masas (SUPUESTOS heredados de DECISIONES.md): patas = volumen del CAD x acero x 0.5 (36.5 kg c/u); mesa 44.8 kg; riel + portico 37.8 kg;
cohete 6 kg con el CM en el pivote. La base va fija al mundo (el flotador no esta validado), asi que su masa no importa.

Uso:
    python generar_stewart.py                     # stewart_6gdl.xml + malla/*.stl
    python generar_stewart.py --sin-limites       # sin limites de las juntas universales
    python generar_stewart.py -o otro.xml
"""

import argparse
import glob
import json
import math
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial.transform import Rotation

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent  # carpeta STEWART 6GDL
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(AQUI))

import acabados
import ensamblador_pata as EP
import pata_cad

MM = 1e-3
RHO_ACERO = 7850.0
RHO_PATA = 0.5 * RHO_ACERO  # SUPUESTO de DECISIONES.md D4: 36.5 kg por pata (volumen del CAD x acero x 0.5)

# --- Cilindro Bosch Rexroth CDH1 40/28, 160 bar y valvula 4WREE (los mismos de MODELOS/MUJOCO/generar_marlup.py) -------------------------
D_PISTON, D_ROD, STROKE = 0.040, 0.028, pata_cad.CARRERA * MM
A_PISTON = math.pi * D_PISTON**2 / 4
A_ANULAR = A_PISTON - math.pi * D_ROD**2 / 4
P_SUPPLY = 160e5
F_EXT, F_RET = A_PISTON * P_SUPPLY, A_ANULAR * P_SUPPLY  # 20.1 kN / 10.3 kN
V_MAX, TAU_VALV, KV_HIDR = 0.29, 0.005, 5e4  # m/s, s, N/(m/s)
L_MIN = pata_cad.L_MIN * MM  # entre centros de junta con el pistón retraido [m]
PIN = 0.03  # semiancho entre los dos `connect` que cierran el pasador A1 de la mesa [m]

# --- Masas del prototipo ------------------------------------------------------------------------------------------------------------
M_MESA, M_RIEL_PORTICO, M_COHETE = 44.8, 1.56 + 36.27, 6.0  # mesa_hexagono.json, riel_mesa.json
Z_BASE_INI = 0.3  # [m] altura inicial de la base flotante; simular_stewart.py la lleva al equilibrio


def f(*v):
    return " ".join(f"{a:.9g}" for a in np.ravel(v))


def quat(R):
    """Cuaternion (w, x, y, z) de una matriz de rotacion."""
    x, y, z, w = Rotation.from_matrix(R).as_quat()
    return np.array([w, x, y, z])


def unit(v):
    return np.asarray(v, float) / np.linalg.norm(v)


# ------------------------------------------------------------------ masas e inercias
def props(malla_mm, rho=None, masa=None):
    """(masa [kg], CM [m], inercia respecto al CM [kg m^2]) de una malla CERRADA en mm, con densidad rho o con la masa dada."""
    m = malla_mm.copy()
    m.apply_scale(MM)
    m.density = rho if masa is None else masa / m.volume
    mp = m.mass_properties
    return float(mp["mass"]), np.array(mp["center_mass"]), np.array(mp["inertia"])


def combinar(partes):
    """Une [(masa, CM, inercia respecto al CM)] en un solo cuerpo (Steiner); devuelve lo mismo."""
    M = sum(p[0] for p in partes)
    C = sum(p[0] * p[1] for p in partes) / M
    I = np.zeros((3, 3))
    for m, c, Ic in partes:
        d = c - C
        I += Ic + m * (d @ d * np.eye(3) - np.outer(d, d))
    return M, C, I


def inercial(m, c, I):
    """<inertial> con inercia plena (en el marco del cuerpo)."""
    return f'<inertial pos="{f(c)}" mass="{m:.6g}" fullinertia="{f(I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2])}"/>'


def piezas_cad():
    """{nombre de la pieza del CAD (como en anclajes.json): ruta del STL} de pata_cad/ (22 piezas, todas cerradas)."""
    files = {Path(p).stem.split("__", 1)[1]: p for p in glob.glob(str(RAIZ / "pata_cad" / "*__*.stl"))}
    out = {}
    for cuerpo, nombres in EP.DATOS["asignacion"].items():
        for n in nombres:
            hit = [k for k in files if k == n or re.fullmatch(re.escape(n) + r"_Cuerpo\d+", k)]
            assert len(hit) == 1, (n, hit)
            out.setdefault(cuerpo, []).append(files[hit[0]])
    assert sum(len(v) for v in out.values()) == len(files) == 22
    return out


def masas_pata(c_mesa):
    """{cuerpo rigido de la pata: (masa, CM, inercia)} en el marco del cuerpo (el local del CAD; los de la mesa, con el origen en la junta)."""
    out = {}
    for cuerpo, rutas in piezas_cad().items():
        partes = [props(trimesh.load(r), RHO_PATA) for r in rutas]
        m, c, I = combinar(partes)
        if cuerpo in ("anclaje_sup", "cruceta_sup", "vastago"):
            c = c - np.asarray(c_mesa) * MM
        out[cuerpo] = (m, c, I)
    return out


# ------------------------------------------------------------------ mallas
def exportar_mallas(carpeta):
    """Escribe en carpeta/ las mallas (mm) de los 6 cuerpos de la pata en su marco local y copia las del resto del diseno.
    Devuelve {nombre del asset: (archivo, material)}."""
    carpeta.mkdir(exist_ok=True)
    c_l = np.array(EP.DATOS["mesa"]["centro_junta"], float)
    M = EP._mallas()
    assets = {}

    def guardar(nombre, malla, material, desplazar=None):
        m = malla.copy()
        if desplazar is not None:
            m.apply_translation(-desplazar)
        m.export(carpeta / f"{nombre}.stl")
        assets[nombre] = (f"{nombre}.stl", material)

    guardar("anclaje_base", M["anclaje_base"], "negro")
    guardar("cruceta_base", M["cruceta_base"], "negro_satinado")
    guardar("anclaje_sup", M["anclaje_sup"], "negro", c_l)
    guardar("cruceta_sup", M["cruceta_sup"], "negro_satinado", c_l)
    for cuerpo, desp in (("cuerpo", None), ("vastago", c_l)):
        por_material = {}
        for _, malla, mat in EP._subpartes()[cuerpo]:
            por_material.setdefault(mat, []).append(malla)
        for mat, mallas in por_material.items():
            guardar(f"{cuerpo}_{mat}", trimesh.util.concatenate(mallas), mat, desp)
    otros = {
        "base_anillo": ("base_viga_H_anillo.stl", "acero_galvanizado"),
        "placa_mesa": ("mesa_hexagono.stl", "placa_mesa"),
        "riel_portico": ("riel_mesa.stl", "acero"),
        "cohete": ("cohete.stl", "blanco"),
        "flotador_modulos": ("flotador_A/modulos/ensamble_modulos.stl", "plastico_naranja"),
        "flotador_lamina": ("flotador_A/lamina_superior.stl", "aluminio"),
        "flotador_revestimiento": ("flotador_A/revestimiento_interior.stl", "inox"),
    }
    for nombre, (origen, mat) in otros.items():
        shutil.copyfile(RAIZ / origen, carpeta / f"{nombre}.stl")
        assets[nombre] = (f"{nombre}.stl", mat)
    return assets


def material_mjcf(nombre):
    m = acabados.MATERIALES[nombre]
    r, g, b = m["base"]
    esp = min(1.0, 0.7 * m["ks"])
    return (
        f'<material name="{nombre}" rgba="{r:.3f} {g:.3f} {b:.3f} 1" specular="{esp:.2f}" '
        f'shininess="{min(1.0, m["sh"] / 128):.2f}" reflectance="{0.2 * m["env"] * m["metal"]:.2f}"/>'
    )


# ------------------------------------------------------------------ limites de las juntas universales
def limites_junta():
    """Extremos (th1_min, th1_max, th2_min, th2_max) [grados] de la region libre y alcanzable de limite_junta.json, por extremo.
    La region real no es un rectangulo: estos son el contorno exterior; verificar_stewart.py evalua la region con junta_libre()."""
    out = {}
    for clave, (g, th) in EP._libre().items():
        i, k = np.where(g)
        out[clave] = (float(th[i.min()]), float(th[i.max()]), float(th[k.min()]), float(th[k.max()]))
    return out


# ------------------------------------------------------------------ geometria en la pose neutra
def geometria_neutra():
    pj = json.loads((RAIZ / "puntos_union_viga_anillo.json").read_text())
    B, T = np.array(pj["base"]), np.array(pj["mesa"])
    C0 = np.array([0.0, 0.0, T[:, 2].mean()])
    Cb = np.array([0.0, 0.0, B[:, 2].mean()])
    return B, T, C0, Cb


def extremo(clave, J, C, u):
    """Rotaciones (anclaje, cruceta, pierna) del extremo en la pose neutra y sus angulos th1, th2 de limite_junta (grados)."""
    n_w, a1_w = EP.entradas(clave, J, np.eye(3), C)
    RA, RC, RL, _, _ = EP._extremo(clave, n_w, a1_w, u)
    th1, th2 = EP.angulos_junta(clave, n_w, a1_w, u)
    return RA, RC, RL, th1, th2


def generar(carpeta_mallas, con_limites=True, base="fija"):
    """MJCF como texto. base = "fija" (anillo fijo al mundo) o "flotante" (cuerpo libre `base`: el empuje lo aplica simular_stewart.py)."""
    flotante = base == "flotante"
    B, T, C0, Cb = geometria_neutra()
    c_l = np.array(EP.DATOS["mesa"]["centro_junta"], float)
    assets = exportar_mallas(carpeta_mallas)
    masas = masas_pata(c_l)
    lim = limites_junta()
    ejes = {k: (unit(EP.DATOS[k]["eje_pasador_anclaje"]), unit(EP.DATOS[k]["eje_pasador_horquilla"])) for k in ("base", "mesa")}

    def geom(nombre, pos="", q=""):
        return (
            f'<geom type="mesh" mesh="{nombre}" material="{assets[nombre][1]}"'
            + (f' pos="{pos}"' if pos else "")
            + (f' quat="{q}"' if q else "")
            + "/>"
        )

    cuerpo_geoms = "\n          ".join(geom(n) for n in assets if n.startswith("cuerpo_"))
    vastago_geoms = "\n            ".join(geom(n) for n in assets if n.startswith("vastago_"))

    patas, igualdades, actuadores, sensores, anclajes_mesa, masas_mesa, masas_base = [], [], [], [], [], [], []
    for i in range(6):
        n = i + 1
        u = unit(T[i] - B[i])
        L = float(np.linalg.norm(T[i] - B[i])) * MM
        x0 = L - L_MIN
        assert 0 < x0 < STROKE, (n, L)
        RAb, RCb, RLb, t1b, t2b = extremo("base", B[i], Cb, u)
        RAt, RCt, RLt, _, t2t = extremo("mesa", T[i], C0, u)
        a1b, a2b = ejes["base"]
        a1t, a2t = ejes["mesa"]

        def rango(clave, k, th0, signo=1):
            """range del hinge en grados respecto de la pose neutra: q = signo * (th - th0); k = 0: th1, k = 1: th2.
            signo = -1 en la cruceta superior: th2 es el giro de la pierna respecto de la cruceta y ahi la cruceta es la hija."""
            if not con_limites:
                return ""
            lo, hi = signo * (lim[clave][2 * k] - th0), signo * (lim[clave][2 * k + 1] - th0)
            return f' range="{min(lo, hi):.4f} {max(lo, hi):.4f}"'

        anclaje_b = f'<geom type="mesh" mesh="anclaje_base" material="negro" pos="{f(B[i] * MM)}" quat="{f(quat(RAb))}"/>'
        anclajes_mesa.append(
            f'<geom type="mesh" mesh="anclaje_sup" material="negro" pos="{f((T[i] - C0) * MM)}" quat="{f(quat(RAt))}"/>'
        )
        m_a, c_a, I_a = masas["anclaje_sup"]
        masas_mesa.append((m_a, (RAt @ c_a) + (T[i] - C0) * MM, RAt @ I_a @ RAt.T))
        m_ab, c_ab, I_ab = masas["anclaje_base"]
        masas_base.append((m_ab, (RAb @ c_ab) + B[i] * MM, RAb @ I_ab @ RAb.T))
        m_cb, c_cb, I_cb = masas["cruceta_base"]
        m_c, c_c, I_c = masas["cuerpo"]
        m_v, c_v, I_v = masas["vastago"]
        m_ct, c_ct, I_ct = masas["cruceta_sup"]
        patas.append(f"""
      <!-- Pata {n}: L = {L * 1e3:.1f} mm entre centros de junta (x = {x0 * 1e3:.1f} mm de carrera) -->
      {anclaje_b}
      <body name="cruz_b{n}" pos="{f(B[i] * MM)}" quat="{f(quat(RCb))}">
        {inercial(m_cb, c_cb, I_cb)}
        <joint name="u{n}_b1" type="hinge" axis="{f(a1b)}"{rango("base", 0, t1b)}/>
        {geom("cruceta_base")}
        <body name="cuerpo{n}" quat="{f(quat(RCb.T @ RLb))}">
          {inercial(m_c, c_c, I_c)}
          <joint name="u{n}_b2" type="hinge" axis="{f(a2b)}"{rango("base", 1, t2b)}/>
          {cuerpo_geoms}
          <body name="vastago{n}" pos="0 0 {L:.9g}" quat="{f(quat(RLb.T @ RLt))}">
            {inercial(m_v, c_v, I_v)}
            <joint name="x{n}" type="slide" axis="0 0 1" ref="{x0:.9g}" range="0 {STROKE:g}" damping="50" armature="2"/>
            <joint name="giro{n}" type="hinge" axis="0 0 1" damping="1"/>
            {vastago_geoms}
            <site name="p{n}" pos="0 0 0" size="0.012"/>
            <body name="cruz_t{n}" quat="{f(quat(RLt.T @ RCt))}">
              {inercial(m_ct, c_ct, I_ct)}
              <joint name="u{n}_t2" type="hinge" axis="{f(a2t)}"{rango("mesa", 1, t2t, -1)}/>
              {geom("cruceta_sup")}
            </body>
          </body>
        </body>
      </body>""")
        # pasador A1 de la mesa: dos puntos de la cruceta sobre A1 coinciden con la mesa (= bisagra de eje A1 por el centro de junta)
        for s, ab in ((-1, "a"), (1, "b")):
            igualdades.append(f'<connect name="u{n}_t1{ab}" body1="cruz_t{n}" body2="mesa" anchor="{f(s * PIN * a1t)}"/>')
        actuadores.append(
            f'<general name="valvula{n}" joint="x{n}" ctrlrange="-1 1" forcerange="{-F_RET:.0f} {F_EXT:.0f}" '
            f'dyntype="filter" dynprm="{TAU_VALV:g}" gainprm="{KV_HIDR * V_MAX:g}" biastype="affine" biasprm="0 0 {-KV_HIDR:g}"/>'
        )
        sensores.append(f'<jointpos name="pos_x{n}" joint="x{n}"/>')

    # --- mesa: placa + 6 anclajes + riel/portico + cohete (CM en el pivote) ---------------------------------------------------------
    placa = trimesh.load(RAIZ / "mesa_hexagono.stl")
    z_placa = json.loads((RAIZ / "puntos_union_viga_anillo.json").read_text())["mesa_offset_placa"]
    placa.apply_translation([0, 0, z_placa])  # la placa (z = 0 abajo) ya esta en el marco de la mesa: 120 mm sobre el pivote
    riel = trimesh.load(RAIZ / "riel_mesa.stl")  # riel y cohete vienen en coordenadas del mundo

    riel.apply_translation(-C0)
    cohete = trimesh.load(RAIZ / "cohete.stl")
    cohete.apply_translation(-C0)
    m_c, c_c, I_c = props(cohete, masa=M_COHETE)
    carga = [
        props(placa, masa=M_MESA),
        props(riel, masa=M_RIEL_PORTICO),
        (m_c, np.zeros(3), I_c),
    ] + masas_mesa  # cohete: CM en el pivote
    Mm, Cm, Im = combinar(carga)
    offset = float(np.linalg.norm(Cm[:2]))

    flotador = "\n    ".join(geom(n) for n in ("flotador_modulos", "flotador_lamina", "flotador_revestimiento"))
    mallas = "\n    ".join(f'<mesh name="{n}" file="{a}" scale="0.001 0.001 0.001"/>' for n, (a, _) in assets.items())
    mats = sorted({m for _, m in assets.values()})
    z_agua = -(0.668084 - 0.368084)  # flotador_A/resumen.json: francobordo = alto de modulo - calado (SIN validar)

    extra = {}
    if flotante:
        # base libre: masa e inercia del anillo, del casco (uniforme sobre su envolvente: PETG + espuma), de la lamina, del revestimiento y de
        # los 6 anclajes inferiores (los cuerpos de las patas llevan sus propias masas). Masas de flotador_A/resumen.json (SUPUESTOS de D2/D4).
        import flotador_hidro

        r = json.loads((RAIZ / "flotador_A" / "resumen.json").read_text())
        h = r["hidrostatica"]
        _, lamina, liner = (m for _, m in flotador_hidro.malla_hidro())
        partes = [
            props(trimesh.load(RAIZ / "base_viga_H_anillo.stl"), masa=r["supuestos"]["masa_anillo_kg"]),
            props(flotador_hidro.envolvente(), masa=h["masa_casco_kg"]),
            props(lamina, masa=h["m_lamina_sup_kg"]),
            props(liner, masa=h["m_liner_kg"]),
        ] + masas_base
        Mb, Cb_cm, Ib = combinar(partes)
        extra = {"masa_base_kg": round(Mb, 1), "CM_base_mm": [round(v * 1e3, 1) for v in Cb_cm]}
        mat_agua = '<material name="agua" rgba="0.08 0.32 0.5 0.92" specular="0.7" shininess="0.85"/>'  # texto exacto que espera agua_marlup
        estadistica = ""
        mundo = f"""<!-- Superficie del agua: lamina que simular_stewart.py mueve (agua_marlup.Superficie la reemplaza por la malla del oleaje) -->
    <body name="agua" mocap="true">
      <geom name="agua" type="box" size="25 25 0.002" material="agua"/>
    </body>

    <!-- Base libre (6 GDL): origen en la cara inferior del anillo = cara superior del flotador. Masa e inercia desde las mallas.
         El empuje (volumen desplazado bajo la ola) lo aplica simular_stewart.py; este XML solo, sin ese script, se hunde. -->
    <body name="base" pos="0 0 {Z_BASE_INI:g}">
      <freejoint name="base"/>
      {inercial(Mb, Cb_cm, Ib)}
      {geom("base_anillo")}
      {flotador}
      <site name="imu" pos="0 0 0" size="0.02" rgba="1 0 0 1"/>
      {"".join(patas)}
    </body>"""
        pos_mesa = f(0, 0, Z_BASE_INI + C0[2] * MM)
    else:
        mat_agua = '<material name="agua" rgba="0.08 0.32 0.5 0.85" specular="0.7" shininess="0.85"/>'
        estadistica = '<statistic center="0 0 1.2" extent="3.2"/>'
        mundo = f"""<!-- Linea de flotacion de referencia (flotador sin validar): la base va fija, esto es solo visual -->
    <geom name="agua" type="box" pos="0 0 {z_agua:.4f}" size="8 8 0.002" material="agua"/>

    <!-- Base: anillo de viga H + flotador (todo fijo al mundo) -->
    {geom("base_anillo")}
    {flotador}
    <site name="imu" pos="0 0 0" size="0.02" rgba="1 0 0 1"/>
    {"".join(patas)}"""
        pos_mesa = f(C0 * MM)

    xml = f"""<!-- Plataforma Stewart 6-GDL de MARLUP (prototipo RB 1000 mm, patas CDH1 40/28 del CAD de v1). Generado por MUJOCO/generar_stewart.py.
     No editar a mano. Marco: z = 0 en la cara inferior del anillo, metros. Base {base}; mesa libre (6 GDL), 6 valvulas (u en [-1, 1] -> velocidad). -->
<mujoco model="stewart_6gdl_{base}">
  <compiler angle="degree" autolimits="true" meshdir="malla"/>
  <option timestep="0.001" integrator="implicitfast" gravity="0 0 -9.81"/>
  <size memory="40M"/>
  {estadistica}

  <visual>
    <global offwidth="1280" offheight="720" azimuth="135" elevation="-15"/>
    <headlight ambient="0.35 0.35 0.35" diffuse="0.6 0.6 0.6"/>
  </visual>

  <asset>
    <texture name="cielo" type="skybox" builtin="gradient" rgb1="0.55 0.7 0.9" rgb2="0.1 0.15 0.25" width="256" height="256"/>
    {mat_agua}
    {chr(10).join("    " + material_mjcf(m) for m in mats).strip()}
    {mallas}
  </asset>

  <default>
    <geom contype="0" conaffinity="0" density="0"/>
    <joint damping="5" armature="0.01"/>
    <equality solref="0.004 1"/>
  </default>

  <worldbody>
    <light pos="2 -2 6" dir="-0.4 0.4 -1" directional="true"/>
    <camera name="general" pos="5.5 -5.5 2.6" xyaxes="0.707 0.707 0 -0.2 0.2 0.96"/>
    <camera name="juntas" pos="2.4 -1.6 0.9" xyaxes="0.55 0.83 0 -0.16 0.1 0.98"/>
    <geom name="fondo" type="plane" size="0 0 1" pos="0 0 -6" rgba="0.03 0.12 0.2 1"/>
    {mundo}

    <!-- Mesa movil: origen en el pivote (centro de los centros de junta de la mesa) -->
    <body name="mesa" pos="{pos_mesa}">
      <freejoint name="mesa"/>
      {inercial(Mm, Cm, Im)}
      {geom("placa_mesa", f(0, 0, z_placa * MM))}
      {geom("riel_portico", f(-C0 * MM))}
      {geom("cohete", f(-C0 * MM))}
      {chr(10).join("      " + a for a in anclajes_mesa).strip()}
      <site name="mesa_imu" pos="0 0 0" size="0.02" rgba="0 1 0 1"/>
    </body>
  </worldbody>

  <equality>
    {chr(10).join("    " + e for e in igualdades).strip()}
  </equality>

  <actuator>
    <!-- Valvulas 4WREE: u en [-1, 1] -> el cilindro busca la velocidad u*{V_MAX:g} m/s, con fuerza limitada por la presion de
         suministro (A_piston y A_anular x 160 bar). x{{i}} es la carrera desde el retraido: largo entre centros de junta = {L_MIN:.4f} + x -->
    {chr(10).join("    " + a for a in actuadores).strip()}
  </actuator>

  <sensor>
    {chr(10).join("    " + s for s in sensores).strip()}
    <framepos name="pos_mesa" objtype="site" objname="mesa_imu"/>
    <framequat name="quat_mesa" objtype="site" objname="mesa_imu"/>
    <framequat name="quat_base" objtype="site" objname="imu"/>
  </sensor>
</mujoco>
"""
    resumen = {
        "masa_mesa_y_carga_kg": round(Mm, 2),
        "CM_mesa_y_carga_desde_el_pivote_mm": [round(v * 1e3, 1) for v in Cm],
        "desfase_horizontal_CM_mm": round(offset * 1e3, 1),
        "masa_por_pata_kg": round(sum(m for m, *_ in masas.values()), 2),
        **extra,
    }
    return xml, resumen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sin-limites", action="store_true", help="sin limites de angulo en las juntas universales")
    ap.add_argument(
        "--base", choices=("fija", "flotante"), default="fija", help="flotante: cuerpo libre para simular_stewart.py (oleaje)"
    )
    ap.add_argument("-o", "--salida", type=Path)
    a = ap.parse_args()
    if a.salida is None:
        a.salida = AQUI / ("stewart_6gdl.xml" if a.base == "fija" else "stewart_6gdl_flotante.xml")
    xml, resumen = generar(a.salida.parent / "malla", con_limites=not a.sin_limites, base=a.base)
    a.salida.write_text(xml, encoding="utf-8")
    print(f"escrito {a.salida}")
    print(json.dumps(resumen, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
