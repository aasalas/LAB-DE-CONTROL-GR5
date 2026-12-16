# Render fotorrealista de MARLUP v2 (Blender 5.2 + Colab)

Reutiliza la escena del Lab de Control (mar, cielo, sol, 8 cámaras) cambiando solo la plataforma por el Stewart.
**Usa Blender 5.2**: con 4.3 el cielo sale dorado (Nishita interpreta distinto las densidades).

| Archivo | Para qué |
|---|---|
| `escena_stewart.py` | Fotos: una escena por llamada, materiales PBR (`MATERIALES_STW`), 8 cámaras. Entra por STL por material + `meta.json`. |
| `escena_stewart_anim.py` | Video: 73 geoms de `MUJOCO/datos_render/`, pose por cuadro, mar de `oleaje.npz`, cámara fija. **No re-simula.** |
| `posproceso_video.py` | Opcional: rastro rojo de la base y gráfico de pitch/roll (mesa y base) con banda de ±1°. |
| `render_stewart_colab.ipynb` | Cuaderno para Colab (instala Blender 5.2, sube el zip, renderiza). |
| `datos/`, `datos_15g/` | Oleaje de las fotos (nominal y 15° de inclinación). |
| `renders_colab52/` | Las 13 fotos finales (JPG) y la hoja de contacto. |

```
# 1) mallas por material (una vez)
python ../ensamble_completo.py --para-blender malla_nominal
# 2) foto (Blender): --stl malla_nominal --oleaje datos   |   --stl malla_15g --oleaje datos_15g
blender -b -P escena_stewart.py -- --stl malla_nominal --oleaje datos
# 3) video desde la simulación ya hecha (12 s = cuadros 360–719)
blender -b -P escena_stewart_anim.py -- --datos ../MUJOCO/datos_render --ini 360 --fin 719 --res 1080x1920 --samples 64 --denoiser OIDN
```
(`blender` = `C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe` en Windows; los parámetros exactos están en el `argparse` de cada script.)

**Notas de rendimiento (Colab T4):** el denoiser OptiX falla; usar OIDN en GPU (`denoising_use_gpu`), ≈ 6 s por cuadro de 1080×1920 con 64 spp.
La cuota gratuita de GPU se agota: 360 cuadros ≈ 36 min.

**Cámara del video (fija, no se mueve):** ojo (14.148, −13.786, 3.413), lookat (0.239, 0.123, 1.346), FOV vertical 35°, sensor vertical 36 mm.
MARLUP ocupa ~41 % del ancho del cuadro: se priorizó no mover la cámara.
