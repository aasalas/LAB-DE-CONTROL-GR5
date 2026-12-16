"""
Evaluador oficial del concurso interno TECSpace: "¿Quién entrena el mejor agente para MARLUP?".

Califica uno o varios modelos .zip de Stable-Baselines3 (PPO/SAC/TD3) en estados de mar que NO se usan
en `entrenar_rl_marlup.py`, con el mismo entorno (`MarlupEnv`) y el mismo lazo PI de los cilindros.

Uso:
    python concurso_marlup.py equipo_a.zip equipo_b.zip            # tabla de posiciones
    python concurso_marlup.py equipo_a.zip --obs 6dof              # si el agente usa 6D en vez de 12D
    python concurso_marlup.py equipo_a.zip --exacto                # malla exacta del flotador (lento, usar en la final)
    python concurso_marlup.py equipo_a.zip --set final --semilla-final 7   # mares de la final (los fija el jurado)
    python concurso_marlup.py --solo-referencia                    # puntaje de IK + PI, para fijar la vara

Puntaje por mar (0-100): completar los 40 s es obligatorio (si no, 0).
    60 % precisión   = 1 - RMS/1°          (RMS de la inclinación de la mesa tras 10 s de asentamiento)
    40 % pico        = 1 si el pico <= 1°, baja linealmente a 0 en 3°
Puntaje final = promedio de los mares del set. Desempate: menor RMS promedio.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import entorno_marlup as em
import entrenar_rl_marlup as tr
import generar_marlup as g
import simular_marlup as sim

AQUI = Path(__file__).resolve().parent
DURACION = 40.0

# Mares de práctica: ninguno coincide con los (Hs, Tp, dir) fijos del evaluador de entrenamiento.
# El set "final" lo sortea el jurado el día del concurso con una semilla que nadie conoce antes.
SET_PRACTICA = [
    {"nombre": "Calma corta", "hs": 0.7, "tp": 6.0, "direccion": 120.0},
    {"nombre": "Moderado", "hs": 1.4, "tp": 9.5, "direccion": 10.0},
    {"nombre": "Fuerte", "hs": 2.0, "tp": 7.0, "direccion": 200.0},
    {"nombre": "Tormenta larga", "hs": 2.3, "tp": 10.5, "direccion": 300.0},
    {"nombre": "Mar cruzado", "hs": 1.7, "tp": 5.8, "direccion": 75.0},
]


def set_final(semilla: int, n: int = 5):
    rng = np.random.default_rng(semilla)
    return [
        {
            "nombre": f"Final {i + 1}",
            "hs": float(rng.uniform(0.5, 2.3)),
            "tp": float(rng.uniform(5.5, 11.0)),
            "direccion": float(rng.uniform(0.0, 360.0)),
        }
        for i in range(n)
    ]


def puntaje_mar(m: dict) -> float:
    if not m["completado"]:
        return 0.0
    s_rms = float(np.clip(1.0 - m["mesa_rms"] / 1.0, 0.0, 1.0))
    s_pico = float(np.clip(1.0 - max(0.0, m["mesa_max"] - 1.0) / 2.0, 0.0, 1.0))
    return 100.0 * (0.6 * s_rms + 0.4 * s_pico)


def evaluar(politica, mares, obs, hidro, kp):
    filas = []
    for mar in mares:
        _, m = tr.simular_episodio(
            politica,
            modo_obs=obs,
            base="flotante",
            hs=mar["hs"],
            tp=mar["tp"],
            direccion=mar["direccion"],
            duracion=DURACION,
            modo_hidro=hidro,
            kp=kp,
        )
        filas.append(
            {**mar, "puntaje": puntaje_mar(m), "rms": m["mesa_rms"], "pico": m["mesa_max"], "ok": m["completado"]}
        )
    return filas


def resumen(filas):
    return {
        "puntaje": float(np.mean([f["puntaje"] for f in filas])),
        "rms": float(np.mean([f["rms"] for f in filas])),
        "pico": float(np.max([f["pico"] for f in filas])),
        "completados": f"{sum(f['ok'] for f in filas)}/{len(filas)}",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modelos", nargs="*", type=Path, help="modelos .zip de los participantes")
    ap.add_argument("--obs", default="6dof_dinamico", choices=tr.MODOS_PUBLICOS)
    ap.add_argument("--set", dest="set_mares", choices=("practica", "final"), default="practica")
    ap.add_argument("--semilla-final", type=int, default=0, help="semilla del set final (la fija el jurado)")
    ap.add_argument("--exacto", action="store_true", help="malla exacta del flotador (lento)")
    ap.add_argument("--solo-referencia", action="store_true", help="solo califica IK + PI")
    ap.add_argument("--kp", type=float, default=em.KP_DEF)
    ap.add_argument("-o", "--salida", type=Path, default=AQUI / "concurso_resultados.json")
    a = ap.parse_args()

    mares = SET_PRACTICA if a.set_mares == "practica" else set_final(a.semilla_final)
    hidro = "malla" if a.exacto else "lut"

    def pol_ik(obs, env):
        return env.elongacion_a_accion(sim.ik_rps(env.G, float(obs[3]), float(obs[4])))

    def pol_fija(_obs, env):
        return env.elongacion_a_accion(np.full(3, g.X0))

    tabla = {}
    for nombre, pol in {"IK + PI (referencia)": pol_ik, "Sin control": pol_fija}.items():
        tabla[nombre] = evaluar(pol, mares, a.obs, hidro, a.kp)

    if not a.solo_referencia:
        for ruta in a.modelos:
            modelo, _ = tr.cargar_modelo(ruta)

            def pol(obs, env, modelo=modelo):
                act, _ = modelo.predict(obs, deterministic=True)
                return act

            tabla[ruta.stem] = evaluar(pol, mares, a.obs, hidro, a.kp)

    res = {k: resumen(v) for k, v in tabla.items()}
    orden = sorted(res, key=lambda k: (-res[k]["puntaje"], res[k]["rms"]))
    print(f"\n=== CONCURSO MARLUP · set {a.set_mares} · {len(mares)} mares · hidro {hidro} ===")
    print(f"{'#':>2}  {'Participante':<28}{'Puntaje':>8}{'RMS prom':>10}{'Pico máx':>10}{'Completa':>10}")
    for i, k in enumerate(orden, 1):
        r = res[k]
        print(f"{i:>2}  {k:<28}{r['puntaje']:8.1f}{r['rms']:9.2f}°{r['pico']:9.2f}°{r['completados']:>10}")
    a.salida.write_text(json.dumps({"set": a.set_mares, "mares": mares, "detalle": tabla, "resumen": res}, indent=2))
    print(f"\nDetalle por mar: {a.salida}")


if __name__ == "__main__":
    main()
