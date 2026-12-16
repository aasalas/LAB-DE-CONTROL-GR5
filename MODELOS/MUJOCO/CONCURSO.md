# Concurso TECSpace · ¿Quién entrena el mejor agente para MARLUP?

> Esta versión del concurso usa la plataforma v1 (3-RPS). La continuación con la plataforma vigente, el Stewart 6-GDL, se prepara en [`../../STEWART_6GDL/COMPETENCIA_RL.md`](../../STEWART_6GDL/COMPETENCIA_RL.md).

Cada participante (o dupla) entrena un agente RL que mantiene nivelada la mesa 3-RPS sobre la base flotante en oleaje irregular. Gana el agente con mejor puntaje en mares que no vio al entrenar.

## Reglas
1. **Punto de partida:** `entrenar_rl_marlup.py` y `entorno_marlup.py`. El baseline es el PPO publicado (`marlup_rl_ppo.zip`, ≤ 1° con Hs = 2 m).
2. **Libre:** algoritmo (PPO, SAC, TD3), arquitectura, hiperparámetros, recompensa de entrenamiento, aleatorización de mar, curriculum y semillas.
3. **Fijo:** el entorno de evaluación (`MarlupEnv`, PI interno Kp = 20 / Ki = 1, `dt_ctrl` = 0.02 s), la observación (`6dof` 6D o `6dof_dinamico` 12D) y la acción (3 elongaciones). El agente se entrega como `.zip` de Stable-Baselines3 cargable con `cargar_modelo`.
4. **Presupuesto:** una sola máquina de CPU, **máximo 2 h de entrenamiento** declaradas. Sin acceso a los mares del set final.
5. **Entrega:** un `.zip` + una nota de media página (qué cambió y por qué). El nombre del archivo es el nombre del equipo.

## Puntaje (`concurso_marlup.py`)
Por cada mar de 40 s: 0 si no completa; si completa, 60 % precisión (`1 − RMS/1°`) + 40 % pico (1 si ≤ 1°, 0 a partir de 3°). El puntaje final es el promedio de 5 mares; desempata el menor RMS.

```
python concurso_marlup.py mi_equipo.zip                 # práctica (5 mares fijos, rápido)
python concurso_marlup.py a.zip b.zip c.zip --set final --semilla-final <la del jurado> --exacto
python concurso_marlup.py --solo-referencia             # puntaje de IK + PI y "sin control"
```
La tabla siempre incluye a **IK + PI** y **Sin control** como vara. Superar a IK + PI es el mínimo para clasificar.

## Calendario sugerido
| Semana | Qué pasa |
|---|---|
| 1 | Kickoff de 30 min: se explica el entorno, se corre el baseline y se arman equipos. |
| 2–3 | Entrenamiento libre. Tabla de práctica abierta en el canal del grupo. |
| 4 | Final: el jurado sortea la semilla, corre `--set final --exacto` en vivo y se proyecta el video `comparar_video_marlup.py` de los 3 primeros. |

Premios simbólicos sugeridos: mejor puntaje, mejor mejora relativa al baseline y "mejor idea" (voto del grupo).

## Pendiente antes de lanzar
- Verificar el evaluador con la malla `CAD/Flotador MARLUP.STL` (no está en git; en el equipo donde se redactó faltaba, así que **no se corrió aún**).
- Ajustar los umbrales de puntaje cuando se vea el rango real de los equipos.
- Definir fecha, premios y jurado.
