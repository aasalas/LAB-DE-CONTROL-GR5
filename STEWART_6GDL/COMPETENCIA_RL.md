# Concurso de RL sobre MARLUP v2 (Stewart 6-GDL)

Continuación del concurso *¿Quién entrena el mejor agente para MARLUP?* ([`../MODELOS/MUJOCO/CONCURSO.md`](../MODELOS/MUJOCO/CONCURSO.md), v1 de 3 pistones)
con la plataforma vigente. **Estado: el modelo, el mar, el baseline clásico y los datos están listos; falta el entorno Gymnasium y el evaluador.**

## Lo que ya existe

| Pieza | Dónde | Estado |
|---|---|---|
| Modelo MuJoCo de 6 patas, base fija y flotante | `MUJOCO/stewart_6gdl.xml`, `stewart_6gdl_flotante.xml` (los genera `generar_stewart.py`) | Verificado contra el CAD en 7 poses (error < 0.2 mm y < 0.05°) |
| Mar irregular (Pierson-Moskowitz) + empuje del casco | `../MODELOS/MUJOCO/mar_marlup.py` (solo lectura) + `MUJOCO/flotador_hidro.py` | Funciona; flotador **sin validar** (GM 1.4 m, demasiado rígido) |
| Baseline clásico (IK + 6 PI, Kp 20, Ki 1, 10 ms) | `MUJOCO/simular_stewart.py` | **No cumple 1°:** con Hs 2 m, Tp 8 s la mesa llega a 1.84° de roll y 2.03° de pitch |
| Registro de una corrida | `MUJOCO/datos_render/` (`senales.npz`, `trayectoria.npz`, `oleaje.npz`) | Sirve para depurar y para visualizar ganadores |
| Render y video de los finalistas | `render_colab/` | Listo |

## Entorno propuesto (borrador, para confirmar)

- **Acción (6):** mando de cada válvula `u_i ∈ [-1, 1]` (velocidad `u·0.29 m/s`), paso de control de 10 ms (o 20 ms como en v1).
- **Observación:** inclinación y velocidad angular de la base (IMU), roll/pitch de la mesa, carrera `x_i` de las 6 patas y la acción anterior.
  Variante dinámica con 12D como en v1. Sin información privilegiada del mar.
- **Recompensa de entrenamiento:** libre. **Evaluación fija:** error de nivelación de la mesa (roll y pitch) con el mismo puntaje de v1
  (60 % precisión `1 − RMS/1°`, 40 % pico: 1 si ≤ 1°, 0 desde 3°), promedio de 5 mares de 40 s no vistos, mares con `Hs` hasta 2 m.
- **Referencias de la tabla:** *Sin control*, *IK + PI* (el de arriba) y, cuando exista, el PPO de v2.
- **Presupuesto sugerido:** una sola máquina de CPU, 2 h de entrenamiento declaradas.

## Antes de lanzar

1. Escribir `entorno_stewart.py` (Gymnasium) sobre `stewart_6gdl_flotante.xml`, con la dinámica del mar de v1; medir pasos/s (la v1 entrena en ~9 min).
2. Escribir `concurso_stewart.py` (puntaje y tabla) y fijar la semilla del jurado.
3. **Validar o rediseñar el flotador:** con el casco actual la base copia la pendiente de la ola; los resultados de RL no valdrían como predicción física.
4. Entrenar un PPO de referencia y publicar su puntaje junto con el baseline.
5. Decidir si el heave (±1 m de la ola, fuera de la carrera de ±0.27 m) entra o no en el puntaje. Hoy el control solo compensa inclinación.
