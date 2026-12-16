# Decisiones de diseño: nueva versión de MARLUP (plataforma Stewart 6-GDL, prototipo 1:4)

Bitácora de decisiones del flotador. Cada una dice qué se decidió, por qué y qué falta comprobar.

## D1. Perfil de fondo del flotador: V de 15° con aristas vivas (F5), definitivo

**Decisión (2026-12-15, Aarón Salas):** el fondo del flotador es un V de 15° respecto de la horizontal, con la quilla en la línea
central de la banda de cada módulo y las aristas vivas. Es la propia sección del módulo (mismo barrido en los 6 tramos con
inglete de 60°), sin piezas añadidas. Se descartaron las zapatas atornilladas.

**Alternativas evaluadas** (modelo lineal de 1 GDL, Hs 0,5 m a escala, ζ por factor de arista SUPUESTO; inclinación RMS de la base
sin control):

| Perfil | Sección | Fondo plano | ζ | Tp 5,5 s | Tp 7 s | Tp 11 s |
|---|---|---|---|---|---|---|
| F0 | plano, arista viva | 100 % | 0,15 | 12,2° | 9,5° | 4,6° |
| F1 | bisel exterior 20 mm | 82 % | 0,12 | 14,1° | 10,8° | 5,2° |
| F2 | doble bisel 20 mm | 63 % | 0,105 | 16,0° | 12,0° | 5,6° |
| F3 | doble redondeo R25 | 59 % | 0,07 | 20,4° | 15,1° | 6,9° |
| F4 | artesa (bisel 35 mm) | 36 % | 0,095 | 17,5° | 12,9° | 5,9° |
| **F5** | **V 15°, aristas vivas** | **0 %** | **0,14** | **13,7°** | **10,2°** | **4,8°** |

**Por qué F5 y no F0 (que el modelo da como mejor):** el modelo solo ve amortiguamiento y periodo propio, y ahí F0 gana (6 % a 12 %
menos inclinación que F5). F5 se elige por un criterio que el modelo NO calcula: un fondo sin zona plana evita el golpe de agua de
plano (slamming). Es un argumento geométrico general; no se encontraron datos de slamming ni de deadrise para pontones, así que
no está cuantificado. Biselar o redondear (F1 a F4) empeora la respuesta porque quita amortiguamiento por desprendimiento de
vórtices en la arista (tendencia en la literatura: Ikeda, Himeno y Tanaka; Milne, Tong y Graham), por lo que F5 es la opción que
evita el slamming perdiendo menos amortiguamiento.

**Resultado con F5 (margen 70 mm):** 6 tramos: 19,9 kg, calado 127 mm, módulo de 187 mm de alto, GM 52 mm, Tn de alabeo 2,14 s,
sin lastre. 12 mitades de impresión (110 x 175 mm, caben en cama de 250 mm): 20,7 kg, GM 47 mm, Tn 2,25 s.

**Supuestos y riesgos abiertos**
- Los ζ salen de un factor de arista supuesto (F5 = 0,9); no hay medición. El modelo ignora masa añadida, efectos viscosos finos y slamming.
- Tn ≈ 2,1 a 2,3 s está cerca de la ola más corta a escala (2,75 s): el flotador queda próximo a resonancia. Conviene bajar el GM
  (hoy 47 a 52 mm contra 30 mm objetivo) si la prueba lo confirma.
- Quilla central en arista viva: más difícil de imprimir limpia; los 15° (pendiente suave) se imprimen sin soporte.
- Si no hay slamming apreciable en el estanque, F0 daría menos inclinación. La decisión se revisa con la prueba de balanceo libre.

**Verificación pendiente:** imprimir un módulo F5 y uno F0 (los scripts anteriores están en el respaldo, no en el repo) y comparar
con una prueba de balanceo libre (decaimiento) y ensayo de inclinación (ITTC) para medir GM, periodo propio y ζ reales.

## D2. Estructura y división del flotador
Opción A: 6 tramos cortados en los 6 vértices del anillo (ingletes de 60°, el mismo plano de las soldaduras de la viga H). Cada
tramo es una cáscara de PETG (pared 2,5 mm, tapa y fondo de 6 mm) rellena de espuma de PU. Cuelgan de una lámina metálica
superior (aluminio 3 mm, como el flotador original), atornillada al anillo con una plantilla universal de 21 estaciones x 2 agujeros.
Revestimiento interior de inox de 1,5 mm contra el encendido del motor. Para imprimir, cada tramo se parte a la mitad (cortes solo
de impresión).

## D3. Base: anillo de viga H soldada
Hexágono truncado de 6 vigas H de 40x40x5 mm (escala 1:4 supuesta de 160x160x20), todas las uniones a 120° con ingletes de 60°.
Topología Stewart 6-6 alternada (δ = 14°, RB 200 mm). Ver `lista_de_corte_anillo.md`.

## D4. Escala del prototipo: la de v1, por la pata original del CAD y el cilindro Rexroth CDH1 40/28

**Actualización:** RB subió de 760 a 1000 mm (ver D9). Las cifras de base y alcance de abajo son las de RB 760.

**Corrección (15-12-2026):** la primera versión de esta decisión (RB 425 mm, ~0,53 del original) se basó en una **lectura errónea de la hoja
del CDH1**: tomé XC = 252 mm como largo retraído, pero el cuerpo CRECE con la carrera (cota XC + X*). Con 450 mm de carrera el cuerpo mide
702 mm y el cilindro pin a pin va de ~796 mm (retraído) a ~1246 mm (extendido); entre centros de junta de v1 (con herrajes) va de 1005 a 1455 mm.
El CAD original de v1 lo confirma por separado: sus patas miden 1454,7 mm entre centros de junta, "casi extendidas". La plataforma debe ser
del tamaño de v1; el cohete del render (1,05 m) ya estaba a la escala de v1 y no había que achicarlo.

- **Actuador:** Bosch Rexroth CDH1 Ø40/28, carrera 450 mm (RE 17331). Se usan **las mallas originales del CAD de v1** (`pata_cad/`, extraídas con
  `extraer_pata.py`): cuerpo `pipe1`, vástago, conectores, horquillas, bloques de junta y tornillos; el vástago se desliza según la pose
  (`pata_cad.py`). Pata neutra 1230 mm (media carrera).
- **Base:** RB 760 mm (el de v1), perfil de viga H 160×160×20 mm (el del original), 334 kg, 1,56 × 1,81 m. Los puntos de unión son los **centros
  de junta**, 120 mm sobre el anillo (como en el CAD); los de la mesa quedan a 1434 mm sobre la cara inferior del anillo (v1: Z0 = 1,377 m).
- **Alcance (`alcance_patas.py`):** ±20° de inclinación sin heave entra con 57 mm de margen; ±25° sin heave con 16 mm; ±15° con ±100 mm de heave
  entra raspando (4 mm); 20° con ±100 mm de heave y 30° quedan fuera. Si hace falta más que eso, hay que pasar a la versión con más carrera.
- **Flotador (regenerado a esta escala, SIN validar):** 930 kg, calado 407 mm, módulo de 635 mm de alto, GM 402 mm (el de v1 es de 120 mm), Tn 2,6 s.
  La masa sobre el anillo se calcula con las piezas: mesa 45 kg + 6 patas × 36,5 kg (volumen del CAD × acero × 0,5, supuesto) + carga 33,5 kg = 297 kg.
  Queda demasiado rígido (GM 3× el de v1): rediseñarlo o usar el flotador hexagonal de v1 (3,0 m, 0,89 m de alto).
- **Supuestos que siguen abiertos:** masa del cohete (6 kg) y su centro de masa, masa de cada pata, retraído exacto (±40 mm por el ojo del vástago).

## D5. Mesa superior: anillo hexagonal con el centro vacío, ajustada a las uniones

**Decisión (2026-12-15):** la mesa se rediseña como un hexágono equiangular (esquinas a 120°, como la base) en anillo, girado 60° respecto
de la base para que cada par de uniones (60°, 180°, 300° ± 14°) quede sobre una punta, con el centro vacío para encajar el cohete.
**Los lados no copian a la base ni miden lo mismo:** el lado corto (punta) se ajusta a las uniones y los lados largos salen de ahí. Placa plana de acero de 12 mm, banda de 150 mm cuya línea central pasa por las 6 uniones (agujeros Ø28). 44,8 kg, 1,07 × 1,24 m, abertura libre de Ø710 mm inscrito (Ø899 mm circunscrito). El lado corto (punta) mide 425 mm (par de uniones + 90 mm de cada unión a la esquina) y el largo 639 mm. La placa empieza 30 mm sobre los centros de junta. Compromiso: más margen de la unión a la esquina agranda la mesa y la abertura; una banda más angosta también. Parámetros de `mesa_hexagono.py`: `--margen-union`, `--ancho`, `--esp`, `--perno`. Falta contrastar el
diámetro del cohete con la abertura y calcular la rigidez de la placa (no calculada).

## D6. Sujeción de la lanzadera (OPCIONES, por elegir): cohete vertical con su centro de masa (CM) en el eje de rotación

**Requisito (usuario, 15-12-2026):** todas las opciones deben mantener el CM del cohete sobre el eje de rotación. Todas ponen el cohete
vertical por la abertura de la mesa, con su CM en el plano de las uniones, y el pivote del control en ese punto; la cola y el escape quedan
debajo, por las aberturas de la base y del flotador. (Un trípode sobre la mesa, como el original de la UCR, deja el CM alto y fuera del
eje: queda descartado como referencia.) Imágenes en `imagenes_sujecion/`.

| Tipo | Guía del cohete | Simetría | Notas |
|---|---|---|---|
| Riel único | 1 riel a un lado, 2 botones de riel en el cohete | asimétrica: desplaza algo el CM | el estándar en cohetería de alta potencia; contrapeso opcional |
| Varilla | 1 varilla fina, 1 anillo guía en el cohete | asimétrica (menos masa) | solo cohetes ligeros |
| Tubo lanzador | tubo alrededor del cohete, 2 collares | coaxial: el CM queda en el eje | hay que ventilar el escape y el calor |
| Torre de 3 rieles | 3 rieles a 120°, 3 botones | simétrica | más piezas y más precisión de montaje |
| Pedestal con anillo guía | apoyo en la cola + 1 anillo en el plano de la mesa | simétrica | exige deflector de escape (choca con la abertura central) |

**Cuánto importa el desfase:** el CM del conjunto se mueve e = m_guía × d / M_total. Ejemplo con SUPUESTOS (riel de 4 kg a 75 mm del eje,
M_total 57,6 kg): e ≈ 5 mm. `analisis_centro_masa.py` muestra que 50 mm de desfase solo suben un 7 % la fuerza máxima por pata, así
que un riel único sin contrapeso ya queda dentro de tolerancia; con guías asimétricas más pesadas o con un cohete mayor conviene medirlo.
**La altura sí importa:** con el CM a h = 0 el pivote en la mesa y en el CM coinciden; con h = 600 mm el margen de carrera baja de 136 a 71 mm
(20° de inclinación). Por eso el CM del cohete debe quedar a h ≤ 200 mm del plano de las uniones.

**Ajuste y medición (válido para todas):** placa con ranuras para ±30 mm en X-Y, tope con seguro para la altura, 3 celdas de carga bajo tres
apoyos (CM en X-Y = Σ Fi·xi / ΣF) e inclinación a un ángulo conocido para sacar h; el CM del cohete se mide aparte con cuerda o plomada
(NASA). El pivote del control se fija por software en el CM medido.
**Supuestos/riesgos:** el CM del cohete sobre su cola (~0,45 m a esta escala si fuera 45 % de 1,05 m; sin medir); el CM sube al consumirse
el propelente (solo importa en la guía); diámetro real del cohete contra la abertura de Ø380 mm; calor del escape en el tubo o el pedestal.

### D6.1 Prototipo rápido del riel único (15-12-2026) [cifras a RB 760; a RB 1000: pórtico 35,8 kg, carga 42,6 kg, desfase 28,5 mm, contrapeso 12,5 kg]
Se eligió la opción de **riel único**. `riel_mesa.py` arma el prototipo con el cohete del render de la lab de control (HPR Ø156 mm, cuerpo
1,48 m, ojiva 0,42 m, 4 aletas en X, a la escala del render 0,5294: Ø83 mm × 1,05 m; es la escala de v1) y un riel 1010 (25,4 mm) a 68 mm del eje.
El riel va en un **pórtico** a x = 68 mm cuyas medidas salen de la abertura real de la mesa: puente de acero sobre la banda (anclado al centro de
la banda), dos postes de placa que bajan por la abertura y una viga inferior con placa de pie. **Refuerzos:** 4 nervios triangulares en el pie del
riel, 4 en el cruce con el puente, 4 en las esquinas del pórtico y 3 tirantes del riel (a 45 % de su altura) a la banda y a los extremos del puente.
Todo va rígido a la mesa y el CM del cohete queda en el pivote (centros de junta de la mesa).
- **Resultados (a escala v1):** riel de 1,11 m (0,82 kg); pórtico y refuerzos 26,6 kg en acero; carga total 33,5 kg (cohete 6 + riel + pórtico);
  desfase del CM del conjunto móvil 24 mm hacia el riel (se anula con 9,3 kg a −200 mm; en aluminio bajaría a ~12 mm). Los postes pasan a 56 mm del
  borde de la abertura de la mesa y nada del prototipo baja al anillo de la base.
- **Supuestos (no están en el render):** masa del cohete 6 kg y CM al 40 % del largo desde la cola; botones a 260 y 620 mm de la cola; pórtico de acero
  (7850 kg/m³, ×0,85). **Un cohete de 6 kg es muy liviano para un riel 1010 y un pórtico de 27 kg:** probablemente el pórtico está sobredimensionado.
- **Límites del prototipo:** el riel de 1,11 m deja solo ~0,45 m de recorrido guiado para el botón delantero (falta riel más largo para lanzar de
  verdad), no hay tope de apoyo del cohete ni se calculó la flecha.

## D7. Comparación con MARLUP v1 (15-12-2026)
`comparacion_v1.py` dibuja, a la misma escala, v1 (las 54 mallas del CAD, el flotador hexagonal de 3,0 m y el plato de Ø1,30 m) y la plataforma nueva
(`comparacion_v1.png`). Lo que cambia: de 3 a 6 patas; la mesa de un plato circular de Ø1,30 m a un anillo hexagonal con el centro vacío
(1,07 × 1,24 m); la base de un bastidor en Y a un anillo de viga H (mismo RB 760 y mismo perfil 160×160×20); el flotador de 3,0 m a 2,1 × 2,4 m
(sin validar: GM 402 mm contra 120 mm); el cohete pasa por la mesa con el CM en el pivote en vez de ir inclinado en un trípode. Las patas son las
**mismas mallas del CAD** (ver D4); en el panel de v1 el cohete aparece de pie sobre el plato, aunque en el render va inclinado sobre su trípode.
**Registro de errores de escala:** (1) 1:4 y luego RB 425 mm se basaron en leer mal el largo del cilindro; (2) un cohete reducido "proporcional" a
esa plataforma chica se descartó y se eliminó junto con su visualización.

## D8. Base inferior de mayor radio (estudio, 15-12-2026)

- Pregunta: ¿conviene aumentar el radio de la base inferior (RB) manteniendo la pata del CAD (1005 a 1455 mm entre centros de junta, neutra 1230) y la mesa fija (RT 507 mm)?
- Resultado (estudio_base_mayor.py): al pasar RB de 760 a 1050 mm, el punto de operación (centros de junta de la mesa sobre la cara inferior del anillo) baja de 1299 a 1172 mm.
- Las patas se inclinan de 20,3° a 33,3° de la vertical; la abertura libre del anillo pasa de 1173 a 1576 mm.
- La inclinación máxima con heave 0 se mantiene en ~27 a 28°; con heave +100 mm sube de 15° a 17,5°, y con heave -100 mm de 16,5° a 23,5°.
- El heave puro va de -240/+235 mm a -280/+260 mm.
- Si la mesa crece con la base (RT = 2/3 RB), el alcance empeora: con RB 1050, 20° a heave 0, 12° con +100 y 14° con -100.
- Conclusión: es viable y mejora el alcance y el espacio para el escape si la mesa se mantiene.
- Riesgos: la cruceta de la junta trabaja hasta ~33° (falta su límite de ángulo), más acero en la base y un flotador mayor (que ya hay que rehacer).
- La holgura contra la pluma usa un semiángulo de 12° SUPUESTO.

## D9. RB 1000 mm y ensamble exacto de las patas (15-12-2026)

**Ensamble exacto (`extraer_anclajes.py`, `ensamblador_pata.py`).** La pata del CAD se divide en 6 cuerpos rígidos (anclaje, cruceta y horquilla en cada
extremo). La cara plana del anclaje es un disco de Ø116 mm (9869 mm²) a 120 mm del centro de junta, igual en los dos extremos. En el CAD el anclaje de la base
apoya con esa cara exactamente horizontal (normal · vertical = −1,000) y su pasador A1 es tangente (a 0,1°); el de la mesa apoya en una cara inclinada del ápice
(a 45° del eje de la pata). Decisión del usuario: la cara plana del anclaje debe quedar tangente a la cara inferior de la mesa, así que la mesa se trata como la
base: placa a 120 mm sobre los centros de junta, anclaje con su cara horizontal y A1 tangente (la mesa es el espejo de la base). Cada cruceta sale de sus
dos pasadores: A2 = ±(A1 × eje de la pata). Resultado: error 0,000 mm en la coplanaridad de las 12 caras; el ensamblador reproduce la pata del CAD con un
movimiento rígido arbitrario con menos de 0,001 mm. No hacen falta cuñas (se descartó la hipótesis de una cara perpendicular al eje, que era errónea).

**Límite de las juntas (`limite_junta.py`, por interferencia booleana real de las piezas del CAD).** Cono libre en todas las direcciones: 63,6° en la base y
45,8° en la mesa (en alguna dirección llegan a ~107° y ~110°); en la mesa θ1 va de −44° a +57° y θ2 de −66° a +90°; limita siempre el anclaje contra la pierna.
El CAD trabaja a 27° (base) y 45° (mesa).

**Radio de la base (`estudio_base_mayor.py`), con la carrera y las juntas, mesa fija RT 507 mm.** Inclinación máxima con heave 0 / +100 / −100 mm:
RB 760: 27° / 15° / 16°; RB 950: 25° / 16° / 20°; RB 1000: 24° / 17° / 21°; RB 1050: 23° / 17° / 21°; RB 1150: 18° / 18° / 15°. Con RB 1000 el punto de
operación baja de 1299 a 1201 mm, las patas se inclinan 30,8° de la vertical, la abertura del anillo pasa de 1173 a 1506 mm y el heave puro es de −270 / +255 mm.
A partir de ~1050 mm las juntas empiezan a limitar. **Decisión: RB = 1000 mm** (compromiso entre alcance con heave negativo, altura y espacio para el escape).

**Registro de errores:** (1) el largo del cilindro (XC no incluye la carrera); (2) un cohete reducido proporcional al tamaño erróneo; (3) cuñas basadas en una cara
perpendicular al eje; (4) anclajes con giro arbitrario y placa a alturas "a ojo" (30 mm, luego 127 mm).
**Sin resolver:** el flotador (GM de 1394 mm contra 120 mm de v1); la masa del cohete; el pórtico sobredimensionado.

## D10. Riel de 2,11 m y acabados (15-12-2026)

**Riel:** el usuario pidió subirlo medio metro y luego más; quedó con el extremo a 1650 mm sobre el pivote y 460 mm bajo él (2,11 m de largo; el del lanzador
original de la UCR mide 2,44 m). Parámetros `--riel-sup` y `--riel-inf` de `riel_mesa.py`. Riel 1,56 kg; pórtico y refuerzos 36,3 kg (tirantes más largos); carga
43,8 kg; desfase del CM 29 mm (12,9 kg de contrapeso a −200 mm). El botón delantero queda con ~1,45 m de recorrido guiado y el trasero con ~1,8 m. Sin calcular la
flecha de un voladizo tan largo: el riel necesita más apoyos.

**Acabados (`acabados.py`):** lámina superior del flotador de aluminio cepillado (metálico), revestimiento interior de inoxidable pulido, anclajes de las patas
negros (crucetas negro satinado, vástago cromado, cuerpo del cilindro azul Rexroth, módulos del flotador naranja, base de acero pintado, placa de la mesa de acero claro).
En las figuras de matplotlib el metal se simula con brillo especular y reflejo de entorno; `ensamble_completo.glb` lleva materiales PBR (color, metalicidad,
rugosidad) para verlo metálico en cualquier visor 3D. Para imágenes fotorrealistas habría que pasar por Blender (como la lab de control).

**Flujo de iteración (15-12-2026):** a pedido del usuario hay UNA sola visualización, `ensamble_completo.py`, con un rasterizador propio (orden global de caras, caras grandes
subdivididas) que tarda ~8 s en lugar de ~10 min con matplotlib; la pose y la cámara son parámetros. Se eliminó la vista de detalle del flotador.

## D11. Modelo de MuJoCo (16-12-2026)

**Decisión:** `MUJOCO/generar_stewart.py` genera `stewart_6gdl.xml` (fuente de verdad, como `generar_marlup.py` de la lab de control) a partir del propio ensamble:
mismas 12 juntas universales de `ensamblador_pata.py`, mismas mallas, mismo pivote. Base fija; mesa libre de 6 GDL; 6 válvulas con el modelo del cilindro CDH1 de MARLUP.
**Porqué el giro libre del vástago:** con cardán en los dos extremos y un pistón que no gira el mecanismo queda sobrerrestringido (6 restricciones de torsión de las patas
más las 6 axiales); un hinge sobre el eje de la pata deja exactamente 6 GDL (36 - 30) y equivale a que el vástago puede rotar dentro del cilindro.
**Resultado (`verificar_stewart.py`, 7 poses, hasta 24° y +-100 mm):** la mesa llega a menos de 0,2 mm y 0,035°; los 12 cierres, a menos de 0,04 mm; las orientaciones de cruceta y
pierna de las 12 juntas coinciden con las del ensamblador a menos de 0,05°; 12/12 juntas en región libre; margen mínimo al límite 2,4°.
**Error corregido en el camino:** en la cruceta superior el hinge es hijo de la pierna, así que q = -(th2 - th0); con el signo mal el límite saltaba en la pose de 24°.
**Límites:** base fija (flotador sin validar), masas supuestas (ver D4/D6), límites de junta como rectángulo exterior de la región libre y sin límite en el pasador A1 de la mesa
(cerrado con `connect`), sin contactos. Ki = 10 en el PI de verificación porque con Ki = 1 tarda ~20 s en vencer el peso.
