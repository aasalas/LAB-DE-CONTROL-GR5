"""Acabados (materiales) del prototipo: sombreado con brillo especular y entorno para que el metal se vea metalico en las figuras de matplotlib, y
exportacion a GLB con materiales PBR (color base, metalico, rugosidad) para verlo en cualquier visor 3D.

MATERIALES[nombre] = base (RGB), kd (difuso), ks (brillo especular), sh (dureza del brillo), env (reflejo del entorno), metal, rough.
colores_caras(malla, material, vista) -> lista de RGB por cara. exportar_glb(items, ruta) con items = [(malla, material)].
"""
import numpy as np
import trimesh

MATERIALES = {
    "aluminio":         dict(base=(0.82, 0.84, 0.87), kd=0.30, ks=0.95, sh=55, env=0.70, metal=1.0, rough=0.38),   # lamina superior del flotador (aluminio cepillado)
    "inox":             dict(base=(0.90, 0.91, 0.94), kd=0.20, ks=0.95, sh=110, env=0.85, metal=1.0, rough=0.10),   # espejo
    "acero_galvanizado": dict(base=(0.42, 0.44, 0.46), kd=0.70, ks=0.50, sh=30, env=0.30, metal=1.0, rough=0.50),   # base: gris mate oscuro   # revestimiento interior (inoxidable pulido)
    "cromo":            dict(base=(0.86, 0.87, 0.90), kd=0.20, ks=1.00, sh=110, env=0.80, metal=1.0, rough=0.10),  # vastago del cilindro
    "negro":            dict(base=(0.025, 0.025, 0.03), kd=1.00, ks=0.45, sh=45, env=0.10, metal=0.3, rough=0.45), # anclajes de las patas
    "negro_satinado":   dict(base=(0.06, 0.06, 0.07), kd=1.00, ks=0.30, sh=30, env=0.08, metal=0.3, rough=0.55),   # crucetas
    "pintura_azul":     dict(base=(0.07, 0.20, 0.62), kd=1.00, ks=0.40, sh=35, env=0.10, metal=0.1, rough=0.35),   # cuerpo del cilindro Rexroth
    "plastico_naranja": dict(base=(0.82, 0.48, 0.20), kd=1.00, ks=0.10, sh=10, env=0.00, metal=0.0, rough=0.65),   # modulos del flotador (PETG)
    "acero_pintado":    dict(base=(0.33, 0.43, 0.63), kd=1.00, ks=0.30, sh=25, env=0.05, metal=0.2, rough=0.5),    # base de viga H
    "acero":            dict(base=(0.62, 0.65, 0.70), kd=0.60, ks=0.60, sh=40, env=0.40, metal=0.9, rough=0.40),   # herrajes, porticos
    "placa_mesa":       dict(base=(0.76, 0.78, 0.82), kd=0.60, ks=0.55, sh=40, env=0.40, metal=0.8, rough=0.40),
    "blanco":           dict(base=(0.95, 0.95, 0.97), kd=1.00, ks=0.30, sh=30, env=0.05, metal=0.0, rough=0.4),    # cohete
    "gris_oscuro":      dict(base=(0.30, 0.33, 0.37), kd=0.80, ks=0.50, sh=40, env=0.25, metal=0.7, rough=0.4),
}
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
L1, L2 = unit([0.4, -0.5, 0.8]), unit([-0.6, 0.3, 0.4])    # luz principal y de relleno


def colores_caras(m, nombre, vista=(12, -62)):
    mt = MATERIALES[nombre]
    n = m.face_normals
    e, a = np.radians(vista[0]), np.radians(vista[1])
    V = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    H = unit(L1 + V)
    dif = 0.22 + 0.62 * np.clip(n @ L1, 0, 1) + 0.25 * np.clip(n @ L2, 0, 1)
    spec = np.clip(n @ H, 0, 1) ** mt["sh"]
    # entorno: cielo claro arriba, suelo oscuro abajo y una franja de horizonte (la franja da el aspecto de metal pulido)
    t = 0.5 + 0.5 * n[:, 2]
    horiz = np.exp(-((n[:, 2] - 0.05) / 0.25) ** 2)
    env = (0.25 + 0.75 * t ** 1.5 + 0.35 * horiz)[:, None] * np.array([0.92, 0.96, 1.0]) + (1 - t)[:, None] * np.array([0.12, 0.10, 0.08])
    base = np.array(mt["base"])
    col = base[None, :] * (mt["kd"] * dif[:, None] * (1 - 0.5 * mt["metal"])) + mt["ks"] * spec[:, None] + mt["env"] * mt["metal"] * base[None, :] * env
    return [tuple(c) for c in np.clip(col, 0, 1)]


def exportar_glb(items, ruta):
    """items = [(malla, material)]: GLB con materiales PBR (metalico / rugosidad)."""
    esc = trimesh.Scene()
    for k, (m, nombre) in enumerate(items):
        mt = MATERIALES[nombre]
        mm = m.copy()
        mm.visual = trimesh.visual.texture.TextureVisuals(
            uv=np.zeros((len(mm.vertices), 2)),
            material=trimesh.visual.material.PBRMaterial(name=nombre, baseColorFactor=[*(int(255 * c) for c in mt["base"]), 255],
                                                         metallicFactor=mt["metal"], roughnessFactor=mt["rough"]))
        esc.add_geometry(mm, node_name=f"{nombre}_{k}")
    esc.export(ruta)
