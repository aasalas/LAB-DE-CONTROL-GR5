# Stewart 6-GDL de MARLUP en MuJoCo

Modelo multicuerpo del prototipo (RB 1000 mm, 6 patas del CAD de v1 con cilindro Rexroth CDH1 40/28), armado con las mallas del propio diseño
y la pose neutra del ensamble exacto (`ensamble_completo.py`). Misma idea que `LAB-DE-CONTROL-GR5/MODELOS/MUJOCO`: **`generar_stewart.py` es la fuente de
verdad; `stewart_6gdl.xml` no se edita a mano.** Requiere MuJoCo >= 3.0 (probado con 3.3.3), numpy, scipy, trimesh y pillow.

```
python generar_stewart.py                  # stewart_6gdl.xml + malla/*.stl (los copia/recorta desde la carpeta del diseño)
python generar_stewart.py --sin-limites    # sin limites de angulo en las juntas universales
python verificar_stewart.py                # 7 poses contra el ensamble exacto (~10 s)
python verificar_stewart.py --pose 15,90,60 --ver   # una pose (inclinacion deg, direccion deg, heave mm) en el visor
python vista_stewart.py --pose 15,90,60 --camara general -o vista_stewart.png
python -m mujoco.viewer --mjcf stewart_6gdl.xml     # visor 3D (la mesa cae sin control: las valvulas arrancan en 0)
```

## Simulación sobre el mar (la de MARLUP)

```
python simular_stewart.py                      # 40 s, Hs 2 m / Tp 8 s / dir 45°: video_stewart_mar.mp4 + sim_stewart.png (los abre)
python simular_stewart.py --t 10 --rampa 3      # corrida corta (rampa de oleaje de 3 s)
python simular_stewart.py --ver                # además, visor 3D en tiempo real
python generar_stewart.py --base flotante      # regenera stewart_6gdl_flotante.xml (base libre; solo funciona con simular_stewart.py)
```

Es `MODELOS/MUJOCO/simular_marlup.py` adaptado a 6 patas: IMU de la base -> cinemática inversa (mesa horizontal en el mundo, pivote fijo en el marco de
la base) -> 6 PI (Kp = 20, Ki = 1, 10 ms) -> válvulas. **El mar es el de MARLUP, importado sin cambios y en solo lectura** (`MARLUP_MUJOCO` apunta a esa carpeta):
oleaje Pierson-Moskowitz, empuje por volumen sumergido, superficie con malla 64×64 y curvas de nivel, cielo de atardecer, rastro rojo y barra de color.
Lo propio del Stewart: `flotador_hidro.py` (envolvente cerrada del casco), `grabadora_stewart.py` (panel de 6 patas) y la variante flotante del generador.

- **Flotador:** los módulos son cascarones con cavidad; el empuje usa su envolvente exterior (corte por planos + marching cubes, decimada a 12 mil triángulos):
  V = 2.414 m³ contra 2.405 m³ del diseño. En el equilibrio: calado 0.361 m (diseño 0.368), GM +1.43 m (1.39), T_roll 1.4 s, masa total 1272 kg (1267).
  Sigue siendo el flotador SIN validar: tan rígido que la base copia la pendiente de la ola.
- **Resultado (40 s, Hs 2 m, Tp 8 s, rampa 10 s; estadística desde t > 12 s):** base hasta 6.1° de roll y 7.7° de pitch, heave de -0.67 a +1.05 m, deriva de
  -0.54..+1.02 m en x; la mesa queda en 1.84° de roll y 2.03° de pitch: **NO cumple el requisito de 1°**. Error de pistón máximo 20 mm, carrera usada 165..293 mm de 450,
  lazos abiertos 0.05 mm. Es el límite del control clásico (IK + PI con retardo): en la tabla de MARLUP, IK + PI da 3.89° con Hs 2 m y solo el agente RL llega a 0.92°.
  (En 10 s con rampa de 3 s la mesa llegó a 0.95°, pero esa corrida casi no tiene ola desarrollada: no es comparable.)
- El control solo compensa inclinación (como MARLUP); el heave de la ola (±1 m) no cabe en la carrera de ±0.27 m, así que la mesa sube y baja con la base.

## Datos para renderizar en Colab (`datos_render/`)

`simular_stewart.py` guarda, además del video, todo lo necesario para volver a renderizar sin simular (`--sin-datos` lo desactiva; `--carpeta-datos` cambia el destino):
`datos_render/` y `datos_render_stewart.zip` (4.7 MB, listo para subir). Contiene `trayectoria.npz` (pose de los 26 cuerpos móviles cada 10 ms, 4000 pasos), `senales.npz`
(ángulos, carrera, mando, fuerza, η para el panel), `oleaje.npz` (24 componentes: η(x, y, t) exacta), `mallas/*.stl` (18 mallas en mm), `manifest.json` (qué malla va en qué cuerpo,
materiales, oleaje, cámara del video, flotador) y `leer_datos.py` (poses interpoladas, geoms en el mundo, η; `python leer_datos.py` lo comprueba).
El manifiesto trae `render_story`: formato **historia de Instagram 1080×1920 a 30 fps, cámara fija** que encuadra a MARLUP durante toda la corrida (ojo, lookat, FOV y lente de Blender
calculados de la trayectoria real; todo cabe en el cuadro: usa 82 % del ancho y 47 % del alto) y el **rastro rojo** de la base (cada 0.05 s, creciendo con el tiempo).
Comprobado: reconstruir cada malla con (pose del cuerpo) × (pos, quat del manifiesto) coincide con MuJoCo a 0.0001 mm.

## Cadena cinemática

Marco del mundo = el del ensamble (z = 0 en la cara inferior del anillo, metros). Base fija. Cada pata (6 iguales, 6 cuerpos rígidos de `pata_cuerpos/`):

```
mundo --anclaje_base-- U(A1) --> cruz_b --U(A2)--> cuerpo --P (slide z)--> vastago --giro (hinge z)--> --U(A2)--> cruz_t ==U(A1) con 2 connect==> mesa
```

- **Cardán de cada extremo:** dos pasadores A1 (del anclaje) y A2 (de la horquilla) con los ejes medidos en el CAD (`pata_cad/anclajes.json`).
  El pasador A1 de la mesa se cierra con dos `connect` separados a lo largo de A1 (= una bisagra, como el `upu` de MARLUP).
- **Giro libre del vástago (`giro{i}`):** necesario. Con cardán en los dos extremos y un pistón que no gira, las 6 patas sobrerrestringen la mesa.
  Con él quedan 36 coordenadas - 30 restricciones de cierre = 6 GDL. Se corresponde con que el vástago puede rotar dentro del cilindro.
- **Pistón `x{i}`:** carrera 0..0.45 m desde el retraído; largo entre centros de junta = `1.0047 + x` m (neutro 1.230 m, `ref` por pata).
- **Actuador `valvula{i}`:** igual que MARLUP (válvula 4WREE, u en [-1, 1] -> velocidad u·0.29 m/s, fuerza -10.3 / +20.1 kN a 160 bar).
- **Mesa:** cuerpo libre con origen en el pivote (centro de las juntas de la mesa), con placa, 6 anclajes, riel + pórtico y cohete (CM en el pivote).
- **Sensores:** `pos_x{i}`, `pos_mesa`, `quat_mesa`, `quat_base`. Cámaras `general` y `juntas`.

## Verificación (`verificar_stewart.py`)

Para cada pose calcula el largo de las 6 patas por cinemática inversa, lo impone con las 6 válvulas (PI por pata, Kp = 20, Ki = 10, 10 ms) y compara con
`ensamblador_pata.py`. Con Ki = 1 (el de MARLUP) el PI tarda ~20 s en vencer el peso de la mesa; por eso aquí es 10.

| Inclinación / dir. / heave | Error pos. | Error orient. mesa | Cierres | Orientación de las 12 juntas | Juntas libres | Margen al límite |
|---|---|---|---|---|---|---|
| 0° / – / 0 | 0.04 mm | 0.0005° | 0.02 mm | 0.002° | 12/12 | 19.9° |
| 15° / 0° / 0 | 0.04 mm | 0.020° | 0.03 mm | 0.022° | 12/12 | 5.6° |
| 20° / 90° / -100 mm | 0.17 mm | 0.027° | 0.03 mm | 0.033° | 12/12 | 2.4° |
| 24° / 180° / 0 | 0.07 mm | 0.035° | 0.03 mm | 0.041° | 12/12 | 7.0° |

(Las 7 poses de `POSES` pasan; arriba las más exigentes.) Si una pose pide una pata fuera de carrera, el script lo dice en vez de simularla.

## Supuestos y límites (léelos antes de usar el modelo para control)

- **Base fija, sin hidrodinámica.** El flotador está sin validar (GM 1394 mm contra 120 mm de v1), así que solo se dibuja; la línea de flotación es visual.
  Para la base flotante hay que traer `freejoint` + `hidro_marlup.py` + `mar_marlup.py` de MARLUP (6 acciones).
- **Masas (SUPUESTOS de `DECISIONES.md`):** pata 36.45 kg (volumen CAD x acero x 0.5), mesa 44.8 kg, riel + pórtico 37.8 kg, cohete 6 kg con CM al 40 %.
  Mesa + carga = 104.3 kg con el CM a 25 mm del pivote en horizontal (el README del diseño da 29 mm para la carga sin anclajes). La inercia del cohete sale
  de su malla con densidad uniforme y el CM desplazado al pivote; riel y pórtico, también de su malla con densidad uniforme.
- **Límites de las juntas:** son el contorno exterior de la región libre de `limite_junta.json` (un rectángulo). Solo hay límite en 3 de los 4 pasadores
  de cada pata: el A1 de la mesa va cerrado con `connect` y no se puede limitar. `verificar_stewart.py` evalúa la región real con `junta_libre()` (12/12 en todas las poses).
- **Sin contactos.** Las piezas no chocan entre sí (`contype = 0`); la interferencia ya está resumida en los límites de las juntas.
- **Hidráulica simplificada** (igual que MARLUP): sin acumulador, sin cavitación ni fricción del cilindro. La válvula no sostiene carga por sí sola:
  hace falta el integrador del PI.
- **Convención de signo:** el hinge `u{i}_t2` (cruceta superior) mide -(th2 - th0), porque ahí la cruceta es el cuerpo hijo; ya está tenida en cuenta en los `range`.
