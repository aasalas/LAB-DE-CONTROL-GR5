# MARLUP v2 · Plataforma Stewart 6-GDL (prototipo)

> *Ad astra in maris.* Esta es la **versión vigente** de MARLUP. Reemplaza a la v1 (3 pistones, 3-RPS), que se conserva como historia del proyecto
> (etiqueta de git `marlup-v1-3rps` y carpetas `MODELOS/`, `CAD/`, `DOCS/` de la raíz). La v2 tiene más potencial y viabilidad: 6 grados de libertad
> reales, patas del CAD original, base y mesa dimensionadas, modelo de MuJoCo con mar y datos listos para renderizar.

<p align="center">
  <img src="render_colab/renders_colab52/marlup_cam1_3cuartos.jpg" alt="Render de MARLUP v2: plataforma Stewart 6-GDL sobre su flotador, con riel y cohete" width="90%">
  <br>
  <em>MARLUP v2 (Blender/Cycles): Stewart de 6 patas, flotador modular, riel y cohete.</em>
</p>

## Mapa de la carpeta

| Ruta | Qué hay |
|---|---|
| `README.md`, `DECISIONES.md` | Este mapa y la bitácora de decisiones de diseño (D1…D11). |
| `COMPETENCIA_RL.md` | **Concurso de RL sobre la v2:** qué está listo, el baseline, el entorno propuesto y lo que falta. |
| `MUJOCO/` | Gemelo en MuJoCo: modelo, verificación contra el CAD, simulación sobre el mar, `datos_render/`. Ver `MUJOCO/README.md`. |
| `render_colab/` | Escena de Blender 5.2 para Colab (fotos y video 1080×1920 desde `datos_render/`) y 13 fotos finales. Ver `render_colab/README.md`. |
| `pata_cad/`, `pata_cuerpos/` | La pata original de v1 y su división en 6 cuerpos rígidos con anclajes y ejes. |
| `flotador_A/`, `imagenes_sujecion/` | Flotador modular e infografías de la lanzadera. |
| `*.py` de la raíz | Diseño paramétrico (ver tabla de abajo); cada uno regenera sus `.stl`/`.json`. |

Requisitos: Python ≥ 3.10, numpy, scipy, trimesh, matplotlib, pillow; MuJoCo ≥ 3.0 para `MUJOCO/`; Blender 5.2 para `render_colab/`.
Comprobación rápida (~10 s): `cd MUJOCO && python verificar_stewart.py` (debe terminar con *todas las poses reproducen el ensamble exacto*).
Estilo: `ruff check .` (configuración en `ruff.toml`).

## Qué no está en git

Pesan mucho o se regeneran: el video final del render (19 MB, 12 s, 1080×1920), `ensamble_completo.stl` (24 MB; `python ensamble_completo.py --exportar`),
las mallas por material para Blender (`ensamble_completo.py --para-blender <carpeta>`), los zips para Colab y el video de MuJoCo (`simular_stewart.py`).
`extraer_pata.py` necesita `RENDER/cad/*.stl` (no versionado, ver `.gitignore`); su resultado ya está en `pata_cad/`.

Base de viga H soldada en anillo + mesa hexagonal con el centro vacío + flotador modular, con las 6 patas ORIGINALES del CAD de MARLUP v1
(cilindro Bosch Rexroth CDH1 40/28, carrera 450 mm). Las decisiones y su porqué están en `DECISIONES.md`.

## Acabados

Lámina superior del flotador en aluminio (metálico), revestimiento interior en inox, anclajes de las patas negros (ver D10). `ensamble_completo.glb` los trae con materiales PBR.

## Archivos

| Archivo | Qué es |
|---|---|
| `DECISIONES.md` | Bitácora de decisiones (perfil de fondo, estructura, base, escala/actuador, mesa, riel, comparación, ensamble exacto). |
| `base_viga_H.py` | Base: `base_viga_H_anillo.stl`, `lista_de_corte_anillo.md`, `puntos_union_viga_anillo.json` (12 centros de junta). RB 1000 mm. |
| `mesa_hexagono.py` | Mesa: anillo hexagonal de acero con el centro vacío; `mesa_hexagono.stl` y `.json`. |
| `extraer_pata.py`, `pata_cad.py`, `pata_cad/` | Pata original de v1 (22 piezas del CAD) y sus constantes. |
| `extraer_anclajes.py`, `pata_cuerpos/`, `pata_cad/anclajes.json` | La pata dividida en 6 cuerpos rígidos (2 anclajes, 2 crucetas, cuerpo, vástago) con las caras planas y los ejes de pasador. |
| `ensamblador_pata.py` | Ensamble EXACTO por restricciones: cara plana del anclaje tangente a la base y a la mesa, crucetas por sus pasadores. `python ensamblador_pata.py` prueba que reproduce el CAD (< 0,001 mm). |
| `limite_junta.py`, `limite_junta.json` | Rango libre de las juntas universales del CAD por interferencia real. |
| `alcance_patas.py` | Carrera de las 6 patas y deflexión de las juntas en poses de inclinación y heave. |
| `estudio_base_mayor.py` | Estudio del radio de la base (RB) con la carrera y el límite de las juntas. |
| `analisis_centro_masa.py` | Sensibilidad al centro de masa de la carga (ver D6). |
| `riel_mesa.py` | Prototipo del riel único 1010 con el cohete del render, pórtico, nervios y tirantes; `riel_mesa.stl`, `cohete.stl`, `riel_mesa.json`. |
| `flotador_A.py`, `flotador_A/` | Flotador modular de 6 tramos con fondo en V (ver advertencia abajo). |
| `acabados.py` | Materiales (aluminio, inox, cromo, negro, pintura...) con sombreado metálico para las figuras y materiales PBR para el GLB. |
| `ensamble_completo.py` | UNA sola vista del ensamble (`ensamble_completo.png`, ~8 s) para iterar rápido: `--tilt --azim-tilt --dz --vista elev,azim --zoom junta`. Con `--exportar` escribe además `ensamble_completo.stl`, `.glb` (con materiales) y `verificacion_ensamble.json`. |
| `comparacion_v1.py` | Comparación a escala con v1 (CAD real): `comparacion_v1.png`, `comparacion_v1.json`. |
| `MUJOCO/` | Modelo de MuJoCo del ensamble (base fija, 6 patas con cardán + pistón + giro libre, mesa con riel y cohete, 6 válvulas). `generar_stewart.py` genera `stewart_6gdl.xml` y `malla/`; `verificar_stewart.py` lo compara con el ensamble exacto (error < 0,2 mm y < 0,05° en 7 poses hasta 24°). Ver `MUJOCO/README.md` (D11). |
| `imagenes_sujecion/` | Infografías (agy/Gemini Argon) de los tipos de lanzadera con el CM en el eje. Ilustrativas. Falta la del pedestal (`06`). |

Regenerar: `python base_viga_H.py && python mesa_hexagono.py && python riel_mesa.py && python flotador_A.py && python alcance_patas.py && python ensamble_completo.py --exportar`; para iterar solo `python ensamble_completo.py` (comparacion_v1.py es aparte y lenta)
(`extraer_pata.py`, `extraer_anclajes.py` y `limite_junta.py` solo se corren una vez). El flotador usa la mesa y el riel para su balance de masas.

## Cifras (RB 1000 mm)

- **Base:** acero, 427 kg, 1,96 × 2,27 m, viga H 160×160×20 mm (la de v1); centros de junta a 120 mm sobre el anillo; abertura del anillo ~Ø1,5 m.
- **Patas:** las del CAD de v1, 1005 a 1455 mm entre centros de junta (carrera 450), neutra 1230 mm. Junta a 30,8° en neutro.
- **Mesa:** RT 507 mm (fijo), hexágono de 1,07 × 1,24 m, placa de 12 mm, banda de 150 mm, 44,8 kg, abertura Ø710 mm. La placa va a 120 mm sobre los centros de junta (cara plana del anclaje tangente a ella): centros de junta a 1,18 m del anillo.
- **Ensamble exacto:** las 12 caras de anclaje quedan coplanares con su superficie (error 0,000 mm).
- **Alcance (carrera + límite de las juntas):** inclinación máxima 24° sin heave, 17° con +100 mm y 21° con −100 mm; heave puro −270 / +255 mm.
- **Riel y cohete (supuesto: 6 kg, CM al 40 %):** riel de 2,11 m, pórtico 36,3 kg, carga 43,8 kg, desfase del CM 29 mm (12,9 kg de contrapeso a −200 mm lo anulan).

## Advertencias

- **El flotador no está validado.** Se escala por K = RB/200 y a RB 1000 sale de 1267 kg con GM de 1394 mm (el de v1 es de 120 mm): demasiado rígido. Rediseñarlo, o usar el flotador hexagonal de v1 (3,0 m, 0,89 m de alto).
- **Masa del cohete, su CM y la masa de cada pata (36,5 kg) son supuestos.** Un cohete de 6 kg es muy liviano para un pórtico de 36 kg: probablemente está sobredimensionado.
- **Riel de 2,11 m:** ~1,45 m de recorrido guiado; falta el tope de apoyo del cohete y el cálculo de la flecha (necesita más apoyos).

## Pendiente

- Rediseñar o reemplazar el flotador (y rehacer el balance de masas con el cohete real).
- Masa real del cohete y su centro de masa; inclinación y heave máximos a compensar.
- Aligerar el pórtico; riel más largo, tope y flecha.
- Validar el flotador: la base flotante ya corre en MuJoCo (`MUJOCO/simular_stewart.py`), pero con un casco demasiado rígido. Falta además el análisis térmico cerca del escape.
- Entorno Gymnasium del Stewart para el concurso de RL (ver `COMPETENCIA_RL.md`).
