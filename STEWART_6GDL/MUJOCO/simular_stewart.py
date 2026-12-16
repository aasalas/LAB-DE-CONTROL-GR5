"""
Simula el Stewart 6-GDL de MARLUP sobre su base flotante con oleaje, igual que MODELOS/MUJOCO/simular_marlup.py de la lab de control.

Arquitectura (la de MARLUP, prealimentacion pura): IMU de la base (roll, pitch) -> cinematica inversa (mesa horizontal en el mundo, pivote fijo en
el marco de la base) -> x_ref de cada uno de los 6 cilindros -> PI discreto a 10 ms (Kp = 20, Ki = 1, saturacion +-1 con anti-windup por
clamping) -> valvula -> cilindro. El mar es el de MARLUP sin cambios: oleaje irregular Pierson-Moskowitz (mar_marlup.Oleaje), empuje por
volumen sumergido de la malla del flotador recortada contra el plano local de la ola (mar_marlup.Hidrodinamica), superficie visible (agua_marlup)
y rastro rojo de la base. Se importan de la carpeta de MARLUP en SOLO LECTURA (no se escribe nada ahi; ver MARLUP_MUJOCO abajo).

El flotador es el del diseno del Stewart (flotador_A, SIN validar: GM 1394 mm contra 120 mm de v1); su envolvente cerrada sale de flotador_hidro.py.

Uso:
    python simular_stewart.py                       # 40 s, Hs 2 m / Tp 8 s, dir 45 grados, video_stewart_mar.mp4 + grafico PNG, los abre
    python simular_stewart.py --t 10 --rampa 3       # corrida corta
    python simular_stewart.py --hs 1 --tp 6 --dir 0 # otro estado de mar
    python simular_stewart.py --ver                 # ademas, visor 3D en tiempo real
    python simular_stewart.py --sin-video           # solo metricas y grafico
    python simular_stewart.py --camara sigue        # la camara sigue a la base (por defecto queda fija y se ve la deriva)
"""

import argparse
import math
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True  # no escribir __pycache__ en la carpeta de MARLUP (es un repo git de los companeros)

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
MARLUP_MUJOCO = Path(os.environ.get("MARLUP_MUJOCO", str(Path(__file__).resolve().parents[2] / "MODELOS" / "MUJOCO")))
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(AQUI))
sys.path.append(str(MARLUP_MUJOCO))  # al final: los modulos del Stewart tienen prioridad

import agua_marlup
import hidro_marlup
import mar_marlup
import mujoco
import numpy as np
import rastro_marlup

import datos_render
import flotador_hidro
import generar_stewart as G
import grabadora_stewart

TS = 0.01  # periodo del PI [s]
KP, KI = 20.0, 1.0  # controlador unico de MARLUP (simular_marlup.py)
XML = AQUI / "stewart_6gdl_flotante.xml"


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def angulos(R):
    """(roll, pitch) de una matriz de rotacion con convencion R = Rz Ry Rx."""
    return math.atan2(R[2, 1], R[2, 2]), math.asin(max(-1.0, min(1.0, -R[2, 0])))


B, T, C0, _ = G.geometria_neutra()
TL = T - C0


def ik(alpha, theta):
    """Largo de las 6 patas con la mesa horizontal en el mundo: respecto de la base gira R_b^T alrededor del pivote (fijo en el marco de la base).
    Devuelve x_ref = carrera desde el retraido [m]."""
    R = (ry(theta) @ rx(alpha)).T
    P = TL @ R.T + C0
    return np.linalg.norm(P - B, axis=1) * G.MM - G.L_MIN


class FlotadorStewart(hidro_marlup.Flotador):
    """Flotador de MARLUP (misma API: tri, volumen_total, sumergido) con las mallas cerradas del Stewart en vez del STL del CAD de v1."""

    def __init__(self, mallas_mm, paso=0.01):
        tri = np.concatenate([m.triangles for m in mallas_mm]) * 1e-3  # (n, 3, 3) en m, z arriba, cara superior en z = 0
        self.n_original = len(tri)
        self.volumen_exacto = hidro_marlup.volumen(tri)
        self.tri = hidro_marlup.simplificar(tri, paso) if paso else tri
        self.volumen_total = hidro_marlup.volumen(self.tri)


def cargar_modelo(regenerar):
    if regenerar or not XML.exists():
        xml, _ = G.generar(AQUI / "malla", base="flotante")
        XML.write_text(xml, encoding="utf-8")
    return XML.read_text(encoding="utf-8")


def simular(a):
    xml = xml_flotante = cargar_modelo(a.regenerar)
    curvas, nombre_gpu = agua_marlup.resolver_curvas(a.curvas)
    if nombre_gpu is not None:
        print(f"  GPU: {nombre_gpu} -> curvas de nivel como {curvas}")
    xml = agua_marlup.insertar(xml, estilo=a.estilo_mar, curvas=curvas)  # superficie del mar (solo visual)
    if a.cielo == "atardecer":
        xml = agua_marlup.poner_cielo(xml)
    xml = xml.replace(
        'meshdir="malla"', f'meshdir="{(AQUI / "malla").as_posix()}"'
    )  # from_xml_string no conoce la carpeta del XML
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)

    t0 = time.perf_counter()
    flot = FlotadorStewart([malla for _, malla in flotador_hidro.malla_hidro()], paso=a.paso_malla)
    ola_mar = mar_marlup.Oleaje(a.hs, a.tp, a.dir, rampa=a.rampa)
    hid = mar_marlup.Hidrodinamica(m, d, flot, ola_mar)
    hid.mover_agua = False
    print(
        f"  flotador ({time.perf_counter() - t0:.0f} s, {len(flot.tri)} triangulos, V = {flot.volumen_total:.3f} m3): {hid.resumen()}"
    )
    sup = agua_marlup.Superficie(m, ola_mar, exagerar=a.exagerar_olas, estilo=a.estilo_mar, curvas=curvas)

    base_id, mesa_id = m.body("base").id, m.body("mesa").id
    lookat0 = d.xpos[base_id] + (0, 0, 1.0)
    fija = lookat0 if a.camara == "fija" else None
    ids = [i for i in range(1, m.nbody) if m.body_mocapid[i] < 0]  # cuerpos moviles (todos menos el mundo y el agua mocap)
    t_hist, pos_hist, quat_hist = [], [], []
    rastro = rastro_marlup.Rastro(m) if a.rastro else None
    act = [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"valvula{i}") for i in range(1, 7)]
    qx = [m.jnt_qposadr[m.joint(f"x{i}").id] for i in range(1, 7)]

    n_pi = round(TS / m.opt.timestep)
    integ, e_ant, log = np.zeros(6), np.zeros(6), []
    grab, visor = None, None
    if a.video:
        n_cuadro, fps = grabadora_stewart.intervalo(m.opt.timestep, a.fps)
        titulo = f"Stewart 6-GDL · MuJoCo · IK + 6 PI · base flotante · Hs {a.hs:g} m, Tp {a.tp:g} s"
        grab = grabadora_stewart.Grabadora(
            m, a.video, fps, titulo, G.F_EXT, G.STROKE, superficie=sup, fija=fija, rastro=rastro, distancia=a.distancia
        )
    if a.ver:
        from mujoco import viewer

        visor = viewer.launch_passive(m, d)
    t_real = time.perf_counter()

    for k in range(round(a.t / m.opt.timestep)):
        t = d.time
        if k % n_pi == 0:  # PI (y fuerzas del mar) a 10 ms
            V_sum, eta = hid.aplicar(d)
            alpha, theta = angulos(d.xmat[base_id].reshape(3, 3))  # IMU de la base
            x = d.qpos[qx]
            x_ref = ik(alpha, theta)
            e = x_ref - x
            nuevo = integ + KI * TS * (e + e_ant) / 2
            un = KP * e + nuevo
            u = np.clip(un, -1, 1)
            libre = (u == un) | (np.sign(e) != np.sign(un))
            integ[libre] = nuevo[libre]
            e_ant = e
            d.ctrl[act] = u
            t_hist.append(t)
            pos_hist.append(d.xpos[ids].copy())
            quat_hist.append(d.xquat[ids].copy())
            rm, pm = angulos(d.xmat[mesa_id].reshape(3, 3))
            eq = d.efc_type[: d.nefc] == mujoco.mjtConstraint.mjCNSTR_EQUALITY
            viol = np.abs(d.efc_pos[: d.nefc][eq]).max() if eq.any() else 0.0  # apertura de los lazos [m]
            log.append(
                [t, alpha, theta, rm, pm, *x, *x_ref, *u, *d.actuator_force[act], viol, d.xpos[base_id][2], eta, V_sum]
                + [d.xpos[base_id][0], d.xpos[base_id][1]]
            )
        if rastro is not None:
            rastro.registrar(d)
        if grab is not None and k % n_cuadro == 0 and log:
            r = log[-1]
            grab.cuadro(
                d, {"t": d.time, "eta": r[31], "base": r[1:3], "mesa": r[3:5], "x": r[5:11], "u": r[17:23], "F": r[23:29]}
            )
        mujoco.mj_step(m, d)
        if visor is not None:
            if not visor.is_running():
                break
            if k % 16 == 0:
                sup.actualizar(d)
                sup.subir_visor(visor)
                if rastro is not None:
                    if sup.curvas != "lineas":
                        visor.user_scn.ngeom = 0
                    rastro.dibujar(visor.user_scn)
                visor.sync()
                atraso = d.time - (time.perf_counter() - t_real)
                if atraso > 0:
                    time.sleep(atraso)
    if visor is not None:
        visor.close()
    if grab is not None:
        n = grab.cerrar()
        print(f"  video: {a.video} ({n} cuadros, {n / fps:.1f} s a {fps:.1f} fps)")
    print(f"  simulacion: {a.t:g} s en {time.perf_counter() - t_real:.0f} s de reloj")
    if a.datos and len(t_hist) > 2:
        az, el = 135.0, -9.0  # los de grabadora_stewart.Grabadora
        f_cam = np.array(
            [
                math.cos(math.radians(el)) * math.cos(math.radians(az)),
                math.cos(math.radians(el)) * math.sin(math.radians(az)),
                math.sin(math.radians(el)),
            ]
        )
        camara = {"modo": a.camara, "lookat_inicial": lookat0.tolist(), "distancia_m": a.distancia, "azimut_deg": az, "elevacion_deg": el,
                  "ojo_inicial": (lookat0 - a.distancia * f_cam).tolist(), "fov_vertical_deg": float(m.vis.global_.fovy),
                  "nota": "con camara fija el lookat no cambia; con 'sigue' es la posicion de `base` + (0, 0, 1)"}  # fmt: skip
        carpeta, ruta_zip, err = datos_render.guardar(
            m,
            d,
            xml_flotante,
            ola_mar,
            a,
            log,
            t_hist,
            pos_hist,
            quat_hist,
            ids,
            camara,
            AQUI / "malla",
            hid=hid,
            salida=a.carpeta_datos,
        )
        print(
            f"  datos para render: {carpeta} ({len(t_hist)} pasos, {len(ids)} cuerpos; error de reconstruccion {err * 1e3:.3f} mm)"
        )
        print(f"  zip para Colab: {ruta_zip} ({ruta_zip.stat().st_size / 1e6:.1f} MB)")
    return np.array(log)


# columnas de log: 0 t | 1-2 base roll, pitch | 3-4 mesa roll, pitch | 5-10 x | 11-16 x_ref | 17-22 u | 23-28 F | 29 lazos | 30 z base | 31 eta | 32 V | 33-34 x, y base
def reporte(L, a):
    t = L[:, 0]
    est = t > min(a.rampa + 2.0, a.t / 2)  # lo que queda despues de la rampa de oleaje
    deg = np.degrees
    print(
        f"Stewart 6-GDL, IK + 6 PI, base flotante, oleaje Hs {a.hs} m, Tp {a.tp} s, direccion {a.dir} grados, {a.t:g} s (estadistica desde t > {t[est][0]:.1f} s)"
    )
    print(
        f"  base  heave {L[est, 30].min():+.3f} .. {L[est, 30].max():+.3f} m | eta {L[est, 31].min():+.2f} .. {L[est, 31].max():+.2f} m"
    )
    print(
        f"  base  x {L[:, 33].min():+.2f} .. {L[:, 33].max():+.2f} m, y {L[:, 34].min():+.2f} .. {L[:, 34].max():+.2f} m (desde el punto de partida)"
    )
    print(f"  base  max |roll| = {deg(abs(L[est, 1])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 2])).max():6.2f}°")
    mx = max(deg(abs(L[est, 3])).max(), deg(abs(L[est, 4])).max())
    print(
        f"  mesa  max |roll| = {deg(abs(L[est, 3])).max():6.2f}°   max |pitch| = {deg(abs(L[est, 4])).max():6.2f}°   (requisito: 1°)  -> {'CUMPLE' if mx <= 1 else 'NO CUMPLE'}"
    )
    print(
        f"  error de piston max = {1e3 * abs(L[est, 5:11] - L[est, 11:17]).max():.1f} mm, |u| max = {abs(L[est, 17:23]).max():.2f}, "
        f"|F| max = {abs(L[est, 23:29]).max() / 1e3:.1f} kN, carrera usada {1e3 * L[:, 5:11].min():.0f} .. {1e3 * L[:, 5:11].max():.0f} mm de 0 .. 450"
    )
    print(f"  apertura de lazos max = {1e3 * L[:, 29].max():.2f} mm")
    if L[:, 29].max() > 0.01:
        print(
            "  AVISO: los lazos se abrieron mas de 10 mm: el mecanismo no puede seguir esa consigna (la simulacion ya no es fisica)"
        )

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(4, 1, figsize=(10, 12), sharex=True)
    for j, (nom, cb, cm) in enumerate((("roll", 1, 3), ("pitch", 2, 4))):
        ax[j].plot(t, deg(L[:, cb]), color="0.6", label=f"base {nom}")
        ax[j].plot(t, deg(L[:, cm]), color="C0", label=f"mesa {nom}")
        ax[j].axhspan(-1, 1, color="C2", alpha=0.12, label="±1°")
        ax[j].set_ylabel("angulo [°]")
        ax[j].legend(loc="upper right", ncol=3)
        ax[j].grid(alpha=0.3)
    for i in range(6):
        ax[2].plot(t, 1e3 * L[:, 5 + i], color=f"C{i}", label=f"x{i + 1}")
        ax[2].plot(t, 1e3 * L[:, 11 + i], color=f"C{i}", ls="--", lw=0.8)
    ax[2].set_ylabel("vastago [mm] (-- ref)")
    ax[2].legend(loc="upper right", ncol=6)
    ax[2].grid(alpha=0.3)
    ax[3].plot(t, L[:, 31], color="C9", label="eta (ola)")
    ax[3].plot(t, L[:, 30] - L[0, 30], color="C1", label="heave base")
    ax3b = ax[3].twinx()
    ax3b.plot(t, L[:, 32], color="0.5", lw=0.8, label="V sumergido")
    ax3b.set_ylabel("V [m³]")
    ax[3].set_ylabel("[m]")
    ax[3].legend(loc="upper left", ncol=2)
    ax3b.legend(loc="upper right")
    ax[3].grid(alpha=0.3)
    ax[-1].set_xlabel("t [s]")
    fig.suptitle("Stewart 6-GDL en MuJoCo (IK + 6 PI, base flotante)")
    fig.tight_layout()
    png = AQUI / "sim_stewart.png"
    fig.savefig(png, dpi=110)
    print(f"  grafico: {png}")
    return png


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--t", type=float, default=40.0, help="duracion [s]")
    ap.add_argument("--hs", type=float, default=2.0, help="altura significativa de ola [m]")
    ap.add_argument("--tp", type=float, default=8.0, help="periodo de pico [s]")
    ap.add_argument("--dir", type=float, default=45.0, help="direccion media de la ola [°]")
    ap.add_argument("--rampa", type=float, default=10.0, help="rampa de entrada del oleaje [s] (la de MARLUP)")
    ap.add_argument("--estilo-mar", choices=tuple(agua_marlup.ESTILOS), default="deep")
    ap.add_argument("--cielo", choices=("atardecer", "dia"), default="atardecer")
    ap.add_argument("--curvas", choices=agua_marlup.CURVAS, default="auto")
    ap.add_argument("--exagerar-olas", type=float, default=1.0, metavar="K", help="exagera la ola dibujada (solo visual)")
    ap.add_argument("--camara", choices=("fija", "sigue"), default="fija")
    ap.add_argument("--distancia", type=float, default=9.0, help="distancia de la camara [m] (el Stewart es mas alto que MARLUP)")
    ap.add_argument("--sin-rastro", dest="rastro", action="store_false")
    ap.add_argument("--paso-malla", type=float, default=0.01, help="agrupacion de vertices de la malla de empuje [m]")
    ap.add_argument("--regenerar", action="store_true", help="regenera stewart_6gdl_flotante.xml antes de simular")
    ap.add_argument("--ver", action="store_true", help="visor 3D en tiempo real")
    ap.add_argument("--sin-video", dest="video", action="store_false")
    ap.add_argument(
        "--sin-datos", dest="datos", action="store_false", help="no guardar datos_render/ (para renderizar despues en Colab)"
    )
    ap.add_argument(
        "--carpeta-datos",
        type=Path,
        default=None,
        help="donde guardar los datos de render (por defecto datos_render/ junto al script)",
    )
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--no-abrir", action="store_true", help="no abrir el video ni el grafico al terminar")
    a = ap.parse_args()
    ruta = str(AQUI / "video_stewart_mar.mp4")
    a.video = ruta if a.video else None
    L = simular(a)
    png = reporte(L, a)
    if not a.no_abrir and hasattr(os, "startfile"):
        os.startfile(png)
        if a.video:
            os.startfile(a.video)


if __name__ == "__main__":
    main()
