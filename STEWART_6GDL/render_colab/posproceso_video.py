"""Post-procesado del video de MARLUP v2: HUD (t, eta, roll/pitch de base y mesa) + lineplot de las 6 senales de control u1..u6 de los pistones.

Dibuja sobre los PNG de Blender (no toca la escena ni los datos): lee datos_render/senales.npz (u1..u6, 100 Hz). El grafico crece con el tiempo y lleva un cursor.
  python posproceso_video.py --frames frames --out frames_hud [--lista 0,300] [--datos datos_render]
Tamanos relativos al ancho del cuadro (se disenia para 1080x1920).
"""
import argparse
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--datos", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos_render"))
ap.add_argument("--lista", default=None)
ap.add_argument("--fps", type=float, default=30.0)
ap.add_argument("--sin-rastro", action="store_true", help="no dibuja el rastro rojo")
ap.add_argument("--alfa-rastro", type=float, default=0.55, help="opacidad del rastro rojo")
ap.add_argument("--tmax-plot", type=float, default=24.0, help="fin del eje de tiempo del lineplot [s]")
a = ap.parse_args()
sys.path.insert(0, a.datos)
from leer_datos import Datos

D = Datos(a.datos)
CAM = D.manifest["render_story"]["camara"]
RAS = D.manifest["render_story"]["rastro"]
EYE, LOOK, FOV = np.array(CAM["ojo"]), np.array(CAM["lookat"]), np.radians(CAM["fov_vertical_deg"])
_f = (LOOK - EYE) / np.linalg.norm(LOOK - EYE)
_r = np.cross(_f, [0, 0, 1.0])
_r /= np.linalg.norm(_r)
_u = np.cross(_r, _f)
TT = np.arange(0.0, D.t[-1] + 1e-9, RAS["paso_s"])
PB = np.array([D.pose(RAS["cuerpo"], t)[:3, 3] for t in TT])


def proyectar(P, W, H):
    """pixeles de puntos 3D con la camara fija del render (la misma que Blender: sensor vertical, fov vertical)."""
    v = np.asarray(P) - EYE
    xc, yc, zc = v @ _r, v @ _u, v @ _f
    th = np.tan(FOV / 2)
    return np.column_stack([(xc / zc / (th * W / H) + 1) / 2 * W, (1 - yc / zc / th) / 2 * H])


def dibujar_rastro(im, t, S=3):
    """polilinea del origen de `base` (cada 0.05 s hasta t), roja y nitida, encima de la escena (la camara es fija, se proyecta con la misma camara)."""
    W, H = im.size
    n = int(t / RAS["paso_s"]) + 1
    P3 = PB[:n]
    if t > TT[n - 1] + 1e-9:
        P3 = np.vstack([P3, D.pose(RAS["cuerpo"], t)[:3, 3][None, :]])
    if len(P3) < 2:
        return
    px = proyectar(P3, W, H)
    dist = np.linalg.norm(LOOK - EYE)
    ancho = RAS["ancho_m"] * H / (2 * dist * np.tan(FOV / 2))                # px que miden 5 cm a la distancia de la escena
    x0, y0 = np.floor(px.min(0) - 3 * ancho).astype(int)
    x1, y1 = np.ceil(px.max(0) + 3 * ancho).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    cap = Image.new("RGBA", ((x1 - x0) * S, (y1 - y0) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(cap)
    pts = [((x - x0) * S, (y - y0) * S) for x, y in px]
    d.line(pts, fill=(90, 0, 0, 255), width=int((ancho + 3) * S), joint="curve")
    d.line(pts, fill=tuple(int(255 * c) for c in RAS["color_rgb"]) + (255,), width=int(ancho * S), joint="curve")
    cx, cy = pts[-1]
    rr = (ancho * 0.9) * S
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(255, 255, 255, 255), outline=(90, 0, 0, 255), width=S)
    cap = cap.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    cap.putalpha(cap.getchannel("A").point(lambda v: int(v * a.alfa_rastro)))      # opacidad uniforme (los cruces no se acumulan)
    im.alpha_composite(cap, (x0, y0))

sen = np.load(os.path.join(a.datos, "senales.npz"))
COL = [str(c) for c in sen["columnas"]]
DAT = sen["datos"].astype(float)
T = DAT[:, COL.index("t")]
U = np.column_stack([DAT[:, COL.index(f"u{i}")] for i in range(1, 7)])
PALETA = [(255, 176, 0), (100, 200, 255), (0, 210, 140), (255, 235, 90), (190, 150, 255), (255, 120, 80)]
YMIN, YMAX = -0.35, 0.45
TMAX = float(T[-1])


def fuente(px, negrita=False):
    for n in (("arialbd.ttf" if negrita else "arial.ttf"), ("DejaVuSans-Bold.ttf" if negrita else "DejaVuSans.ttf"),
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if negrita else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(n, px)
        except OSError:
            continue
    return ImageFont.load_default()


def senal(nombre, t):
    return float(np.interp(t, T, DAT[:, COL.index(nombre)]))


SERIES = [("base_pitch", "pitch base", (200, 200, 208)), ("base_roll", "roll base", (200, 200, 208)),      # base: desaturada (se dibuja debajo)
          ("mesa_pitch", "pitch mesa", (80, 215, 255)), ("mesa_roll", "roll mesa", (200, 165, 255))]       # mesa: con color
ORDEN_LEY = ["mesa_pitch", "mesa_roll", "base_pitch", "base_roll"]                                         # leyenda: primero la mesa
GRAD = {n: np.degrees(DAT[:, COL.index(n)]) for n, _, _ in SERIES}
Y0_, Y1_ = -7.0, 8.5


def panel_grafico(W, tnow, S=2):
    """lineplot minimalista (fondo transparente): pitch/roll de mesa y de base en grados, banda verde de +-1 grado, texto y lineas con contorno oscuro para leerse sobre el mar."""
    w, h = int(W * 0.92) * S, int(W * 0.33) * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    k = S * W / 1080
    m_l, m_r, m_t, m_b = int(62 * k), int(18 * k), int(40 * k), int(30 * k)
    x0, x1, y0, y1 = m_l, w - m_r, m_t, h - m_b
    f_s = fuente(int(19 * k))
    X = lambda t: x0 + (x1 - x0) * t / a.tmax_plot
    Y = lambda g: y1 - (y1 - y0) * (g - Y0_) / (Y1_ - Y0_)
    sw = max(1, int(1.6 * k))
    d.rectangle([x0, Y(1.0), x1, Y(-1.0)], fill=(70, 220, 120, 85))                          # banda verde: +-1 grado
    d.text((x1 - 4 * k, Y(1.0) - 3 * k), "±1°", fill=(150, 255, 180, 255), font=f_s, anchor="rb", stroke_width=sw, stroke_fill=(0, 0, 0, 200))
    d.line([(x0, Y(0)), (x1, Y(0))], fill=(255, 255, 255, 120), width=max(1, S))
    for g in (-5, 5):
        d.line([(x0, Y(g)), (x1, Y(g))], fill=(255, 255, 255, 45), width=max(1, S))
    for g in (-5, 0, 5):
        d.text((x0 - 8 * k, Y(g)), f"{g:+d}°" if g else "0°", fill=(255, 255, 255, 255), font=f_s, anchor="rm", stroke_width=sw, stroke_fill=(0, 0, 0, 200))
    for tt in range(0, int(a.tmax_plot) + 1, 6):
        d.text((X(tt), y1 + 5 * k), f"{tt} s", fill=(255, 255, 255, 255), font=f_s, anchor="mt", stroke_width=sw, stroke_fill=(0, 0, 0, 200))
    n = int(np.searchsorted(T, tnow, side="right"))
    paso = 4
    for nom, _, col in SERIES:
        pts = [(X(T[j]), Y(GRAD[nom][j])) for j in range(0, max(n, 2), paso)]
        if len(pts) > 1:
            d.line(pts, fill=(0, 0, 0, 110), width=int(5.5 * k), joint="curve")                # contorno oscuro
            d.line(pts, fill=col + (255,), width=int(3 * k), joint="curve")
    d.line([(X(tnow), y0), (X(tnow), y1)], fill=(255, 255, 255, 110), width=max(1, S))
    por_nom = {n: (e, c) for n, e, c in SERIES}
    for q, nom in enumerate(ORDEN_LEY):                                                   # leyenda en una fila: mesa (color) y luego base (gris)
        etq, col = por_nom[nom]
        xx = x0 + (x1 - x0) * (0.25 * q)
        yl = y0 - 18 * k
        d.line([(xx, yl), (xx + 24 * k, yl)], fill=col + (255,), width=int(4 * k))
        d.text((xx + 30 * k, yl), etq, fill=col + (255,), font=f_s, anchor="lm", stroke_width=sw, stroke_fill=(0, 0, 0, 200))
    return im.resize((w // S, h // S), Image.LANCZOS)


def panel_datos(W, t):
    w, h = int(W * 0.94), int(W * 0.155)
    im = Image.new("RGBA", (w, h), (10, 14, 22, 175))
    d = ImageDraw.Draw(im)
    f1, f2 = fuente(int(34 * W / 1080), True), fuente(int(26 * W / 1080))
    d.text((int(24 * W / 1080), int(14 * W / 1080)), f"MARLUP v2 · Stewart 6-GDL    t = {t:5.1f} s    oleaje η = {senal('eta', t):+.2f} m", fill=(245, 245, 250), font=f1)
    r2d = 180.0 / np.pi
    d.text((int(24 * W / 1080), int(68 * W / 1080)), f"base:  roll {senal('base_roll', t) * r2d:+5.1f}°   pitch {senal('base_pitch', t) * r2d:+5.1f}°", fill=(255, 190, 120), font=f2)
    d.text((int(24 * W / 1080), int(104 * W / 1080)), f"mesa:  roll {senal('mesa_roll', t) * r2d:+5.1f}°   pitch {senal('mesa_pitch', t) * r2d:+5.1f}°   (nivelada)", fill=(130, 230, 170), font=f2)
    return im


os.makedirs(a.out, exist_ok=True)
if a.lista:
    ks = [int(x) for x in a.lista.split(",")]
else:
    ks = sorted(int(os.path.basename(p)[2:6]) for p in glob.glob(os.path.join(a.frames, "f_*.png")))
for k in ks:
    src = os.path.join(a.frames, f"f_{k:04d}.png")
    dst = os.path.join(a.out, f"f_{k:04d}.png")
    if os.path.exists(dst) or not os.path.exists(src):
        continue
    im = Image.open(src).convert("RGBA")
    W, H = im.size
    t = k / a.fps
    if not a.sin_rastro:
        dibujar_rastro(im, t)
    pg = panel_grafico(W, t)
    im.alpha_composite(pg, ((W - pg.width) // 2, H - pg.height - int(0.035 * H)))
    im.convert("RGB").save(dst)
print("listo", len(ks))
