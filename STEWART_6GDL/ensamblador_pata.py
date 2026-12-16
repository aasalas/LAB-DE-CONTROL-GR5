"""Ensamble EXACTO de una pata de MARLUP v1 por restricciones (mates), con las 6 piezas rigidas extraidas del CAD (pata_cuerpos/).

Cada extremo es una junta universal: anclaje (fijo a la base o a la mesa) -- pasador A1 -- cruceta -- pasador A2 -- horquilla (fija al
cuerpo o al vastago). Restricciones, por extremo:
  1. La cara plana del anclaje (disco de Ø116 mm, a 120 mm del centro de junta) queda COPLANAR y en contacto con la superficie de apoyo
     (la cara superior de la base o la inferior de la mesa), cuya normal es la de la base o la de la mesa.
  2. El centro de junta coincide con el punto de union.
  3. El pasador A1 del anclaje queda tangente (perpendicular a la direccion al centro de la plataforma), como en el CAD.
  4. El pasador A2 de la horquilla es perpendicular a A1 y al eje de la pata: A2 = ±(A1 x u) (signo del CAD). Eso fija la cruceta y la horquilla sin ambiguedad. En la base A1 es tangente con el signo del CAD (la cara plana del anclaje es exactamente horizontal alli: normal·vertical = -1.000); la mesa es su espejo.
El vastago y el cuerpo comparten el eje u; el vastago entra mas o menos en el cuerpo segun el largo.
colocar(Jb, Jt, Rb, Rt, Cb, Ct) devuelve [(nombre, malla)] en coordenadas de mundo; Rb, Rt son las rotaciones de la base y de la mesa.
verificar() reproduce el CAD y reporta los errores. Datos de pata_cad/anclajes.json (extraer_anclajes.py).
"""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import trimesh

AQUI = Path(__file__).parent
DATOS = json.loads((AQUI / "pata_cad" / "anclajes.json").read_text(encoding="utf-8"))
INFO = json.loads((AQUI / "pata_cad" / "info.json").read_text())
L_CAD = INFO["L_cad_entre_centros_de_junta"]
D_CARA = DATOS["base"]["distancia_cara_a_centro_junta"]            # 120 mm: del centro de junta a la cara plana, igual en los dos extremos
COLOR = {"anclaje_base": (0.04, 0.04, 0.045), "anclaje_sup": (0.04, 0.04, 0.045), "cruceta_base": (0.13, 0.13, 0.15), "cruceta_sup": (0.13, 0.13, 0.15),
         "cuerpo": (0.10, 0.25, 0.70), "vastago": (0.82, 0.83, 0.85)}
MATERIAL = {"anclaje_base": "negro", "anclaje_sup": "negro", "cruceta_base": "negro_satinado", "cruceta_sup": "negro_satinado", "cuerpo": "pintura_azul", "vastago": "cromo"}
SIGNO_A1 = {"base": float(DATOS["convencion"]["base"]["signo_A1_respecto_tangente"]), "mesa": -float(DATOS["convencion"]["base"]["signo_A1_respecto_tangente"])}   # la mesa es el espejo de la base
EXT = {"base": ("anclaje_base", "cruceta_base", "cuerpo"), "mesa": ("anclaje_sup", "cruceta_sup", "vastago")}
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


@lru_cache(maxsize=1)
def _mallas():
    return {n: trimesh.load(AQUI / "pata_cuerpos" / f"{n}.stl") for n in COLOR}


PIEZA_MATERIAL = {"pipe1": "pintura_azul", "connecting_pipe": "cromo", "rotate": "negro", "joint_block": "negro"}   # como el render anterior; el resto (conectores, pernos): acero


@lru_cache(maxsize=1)
def _subpartes():
    """cuerpo y vastago partidos por material segun la pieza original del CAD (la de la cara mas cercana): {cuerpo: [(sufijo, malla, material)]}."""
    import glob

    from scipy.spatial import cKDTree
    pts, lab = [], []
    for f in sorted(glob.glob(str(AQUI / "pata_cad" / "*__*.stl"))):
        nom = Path(f).stem.split("__", 1)[1]
        base = nom.split("_")[0] if nom.startswith(("pipe1", "joint")) is False else nom
        clave = next((k for k in PIEZA_MATERIAL if nom.lower().startswith(k.lower())), "acero")
        p = trimesh.sample.sample_surface(trimesh.load(f), 6000, seed=0)[0]
        pts.append(p)
        lab += [clave] * len(p)
    arbol, lab = cKDTree(np.vstack(pts)), np.array(lab)
    out = {}
    for cuerpo in ("cuerpo", "vastago"):
        m = _mallas()[cuerpo]
        etq = lab[arbol.query(m.triangles_center)[1]]
        out[cuerpo] = [(k, m.submesh([np.where(etq == k)[0]], append=True), PIEZA_MATERIAL.get(k, "acero")) for k in sorted(set(etq))]
    return out


def _tri(a, b):
    """Base ortonormal (columnas) con primer eje a y segundo b (se asume a perpendicular a b)."""
    return np.column_stack([a, b, np.cross(a, b)])


def _extremo(clave, n_w, a1_w, u_w):
    """Rotaciones (anclaje, cruceta, pierna) del extremo `clave`. a1_w ya lleva su signo; A2 = ±(A1 x u) con el signo que tiene en el CAD."""
    d = DATOS[clave]
    n_l, a1_l, a2_l = unit(d["cara_plana"]["normal"]), unit(d["eje_pasador_anclaje"]), unit(d["eje_pasador_horquilla"])
    z = np.array([0.0, 0.0, 1.0])
    sg = np.sign(np.cross(a1_l, z) @ a2_l)                      # lateralidad del CAD
    a2 = sg * unit(np.cross(a1_w, u_w))
    RA = _tri(a1_w, n_w) @ _tri(a1_l, n_l).T
    RC = _tri(a1_w, a2) @ _tri(a1_l, a2_l).T
    RL = np.column_stack([a2, np.cross(u_w, a2), u_w]) @ np.column_stack([a2_l, np.cross(z, a2_l), z]).T
    return RA, RC, RL, a1_w, a2


def colocar(Jb, Jt, Rb=None, Rt=None, Cb=None, Ct=None):
    Jb, Jt = np.asarray(Jb, float), np.asarray(Jt, float)
    Rb = np.eye(3) if Rb is None else Rb
    Rt = np.eye(3) if Rt is None else Rt
    Cb = np.array([0.0, 0.0, Jb[2]]) if Cb is None else np.asarray(Cb, float)
    Ct = np.array([0.0, 0.0, Jt[2]]) if Ct is None else np.asarray(Ct, float)
    u = unit(Jt - Jb)
    M = _mallas()
    out, info = [], {}
    for clave, J, Rs, C, nz, c_l in (("base", Jb, Rb, Cb, -1.0, np.zeros(3)), ("mesa", Jt, Rt, Ct, +1.0, np.array(DATOS["mesa"]["centro_junta"], float))):
        rad = Rs.T @ (J - C)                                     # direccion al exterior en el marco de la base o de la mesa
        rad[2] = 0.0
        tg = unit([-rad[1], rad[0], 0.0])
        n_w, a1_w = Rs @ np.array([0.0, 0.0, nz]), Rs @ (SIGNO_A1[clave] * tg)
        RA, RC, RL, a1, a2 = _extremo(clave, n_w, a1_w, u)
        info[clave] = {"T": {}}
        for nombre, R_ in zip(EXT[clave], (RA, RC, RL)):
            partes = [(nombre, M[nombre], None)] if nombre not in _subpartes() else [(f"{nombre}/{k}", mm, mat) for k, mm, mat in _subpartes()[nombre]]
            for nm, mm, mat in partes:
                m = mm.copy()
                m.vertices = (m.vertices - c_l) @ R_.T + J
                if mat:
                    MATERIAL[nm] = mat
                out.append((nm, m))
            info[clave]["T"][nombre] = (R_, J, c_l)               # transformacion rigida del cuerpo: v_mundo = (v - c_l) @ R_.T + J
        info[clave].update({"A1": a1, "A2": a2, "n": n_w, "deflexion_deg": float(np.degrees(np.arccos(np.clip(abs(n_w @ u), 0, 1))))})
    return out, info


def entradas(clave, J, Rs, C):
    """(n_w, a1_w) del anclaje del extremo `clave` en la pose: normal de la superficie de apoyo y pasador A1 tangente (con el signo del CAD)."""
    rad = Rs.T @ (J - C)
    rad[2] = 0.0
    tg = unit([-rad[1], rad[0], 0.0])
    return Rs @ np.array([0.0, 0.0, -1.0 if clave == "base" else 1.0]), Rs @ (SIGNO_A1[clave] * tg)


@lru_cache(maxsize=1)
def _libre():
    j = json.loads((AQUI / "limite_junta.json").read_text(encoding="utf-8"))
    return {k: (np.array(j[k]["malla"]["libre_y_alcanzable"], bool), np.array(j[k]["malla"]["th_deg"], float)) for k in ("base", "mesa")}


def angulos_junta(clave, n_w, a1_w, u_w):
    """(th1, th2) en grados, con la convencion de limite_junta.py: th1 sobre A1 (cruceta y pierna), th2 sobre A2 ya girado (solo la pierna)."""
    from scipy.spatial.transform import Rotation as Rot
    d = DATOS[clave]
    a1_l, a2_l = unit(d["eje_pasador_anclaje"]), unit(d["eje_pasador_horquilla"])
    RA, RC, RL, _, _ = _extremo(clave, n_w, a1_w, u_w)
    th1 = float(Rot.from_matrix(RA.T @ RC).as_rotvec() @ a1_l)
    r1 = Rot.from_rotvec(np.radians(th1) * a1_l).as_matrix()
    th2 = float(Rot.from_matrix(r1.T @ (RA.T @ RL)).as_rotvec() @ a2_l)
    return float(np.degrees(th1)), float(np.degrees(th2))


def junta_libre(clave, th1, th2):
    """True si (th1, th2) cae en una celda libre y alcanzable de la malla de limite_junta.json (paso 5 grados, fuera de rango = ocupado)."""
    g, th = _libre()[clave]
    i, k = int(round((th1 - th[0]) / 5.0)), int(round((th2 - th[0]) / 5.0))
    return bool(0 <= i < g.shape[0] and 0 <= k < g.shape[1] and g[i, k])


def juntas_de_la_pose(B, P, Rm, Cb, Ct):
    """Para las 6 patas de una pose: lista de (clave, i, th1, th2, libre)."""
    out = []
    for i in range(6):
        u = unit(P[i] - B[i])
        for clave, J, Rs, C in (("base", B[i], np.eye(3), Cb), ("mesa", P[i], Rm, Ct)):
            n_w, a1_w = entradas(clave, J, Rs, C)
            t1, t2 = angulos_junta(clave, n_w, a1_w, u)
            out.append((clave, i, t1, t2, junta_libre(clave, t1, t2)))
    return out


def probar_angulos():
    """th1 = 20 grados sobre A1 del CAD (pierna girada 20 grados alrededor de A1) debe dar (20, 0); y 15 sobre A2 un (0, 15)."""
    from scipy.spatial.transform import Rotation as Rot
    r = {}
    for clave in ("base", "mesa"):
        d = DATOS[clave]
        n_l, a1_l, a2_l = unit(d["cara_plana"]["normal"]), unit(d["eje_pasador_anclaje"]), unit(d["eje_pasador_horquilla"])
        z = np.array([0.0, 0.0, 1.0])
        u1 = Rot.from_rotvec(np.radians(20) * a1_l).as_matrix() @ z
        r[clave + "_th1_20"] = tuple(round(v, 2) for v in angulos_junta(clave, n_l, a1_l, u1))
        Rr = Rot.from_rotvec(np.radians(20) * a1_l).as_matrix() @ Rot.from_rotvec(np.radians(15) * a2_l).as_matrix()
        r[clave + "_th1_20_th2_15"] = tuple(round(v, 2) for v in angulos_junta(clave, n_l, a1_l, Rr @ z))
    return r


def verificar():
    """Reproduce la pata del CAD con movimientos rigidos arbitrarios y mide errores; comprueba tambien una pose cualquiera."""
    rng = np.random.default_rng(1)
    M = _mallas()
    from scipy.spatial.transform import Rotation as Rot
    Rg = Rot.random(random_state=1).as_matrix()
    tg = rng.normal(size=3) * 500
    errs = {}
    Jb_l, Jt_l = np.zeros(3), np.array(DATOS["mesa"]["centro_junta"], float)
    for clave, J_l, (nombres) in (("base", Jb_l, EXT["base"]), ("mesa", Jt_l, EXT["mesa"])):
        d = DATOS[clave]
        n_w = Rg @ unit(d["cara_plana"]["normal"])
        a1_w = Rg @ unit(d["eje_pasador_anclaje"])
        u = Rg @ np.array([0, 0, 1.0])
        RA, RC, RL, a1, a2 = _extremo(clave, n_w, a1_w, u)
        for nombre, R_ in zip(nombres, (RA, RC, RL)):
            esp = (M[nombre].vertices - J_l) @ Rg.T + Rg @ J_l + tg
            c_l = J_l if clave == "base" else np.array(DATOS["mesa"]["centro_junta"], float)
            got = (M[nombre].vertices - c_l) @ R_.T + Rg @ J_l + tg
            errs[nombre] = float(np.abs(got - esp).max())
    return errs


if __name__ == "__main__":
    print("prueba de angulos (esperado (20,0) y (20,15)):", probar_angulos())
    e = verificar()
    print("error maximo de reproducir el CAD con un movimiento rigido arbitrario [mm]:", {k: f"{v:.2e}" for k, v in e.items()})
    print("peor caso:", max(e.values()))
