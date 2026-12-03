"""Simulación reducida de vidas completas (guía §4.5) para entrenar y evaluar el monitor.

Cada unidad es un ascensor que acumula viajes en pasos de `viajes_por_paso`. En cada paso:
  1. se convierten los viajes en exposición por reloj (horas de motor, maniobras, ciclos de puerta);
  2. avanza la degradación verdadera (src/planta/degradacion.py);
  3. se "observan" algunos viajes y una apertura de puerta con la física reducida y los sensores
     externos virtuales, y se resumen en características por paso (solo señales observables);
  4. si un mecanismo llega al fin de vida (D >= 1) se registra y se sustituye (instancia nueva).

Salida: una tabla larga con una fila por (unidad, paso) con características observables y,
aparte, columnas `verdad_*` (daño y RUL verdaderos) que SOLO se usan para evaluar.

Reloj de la tabla: viajes acumulados de la unidad. La conversión a calendario se hace aparte con
el perfil de uso (guía §7.5).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.planta import parametros
from src.planta.degradacion import EstadoDegradacion, cargar_config
from src.planta.puertas import ModeloPuertas
from src.planta.traccion import ModeloTraccion
from src.sensores import virtuales

MECANISMOS = ["T01_engranajes", "T02_aceite", "T03_rodamientos", "T04_devanado", "T05_contactores",
              "P01_motor_puerta", "P02_correa", "P03_rodillos", "P04_contacto_enclavamiento"]


def simular_unidad(unidad: int, semilla: int, viajes_totales: float, viajes_por_paso: float = 4000,
                   viajes_observados: int = 3, p=None, cfg=None) -> tuple[pd.DataFrame, list]:
    p = p or parametros.cargar()[0]
    cfg = cfg or cargar_config()
    trac, puer = ModeloTraccion(p), ModeloPuertas(p)
    degr = EstadoDegradacion(cfg, semilla=semilla)
    rng = np.random.default_rng(np.random.SeedSequence([semilla, 999]))  # flujo de observación
    n_pisos = int(p["edificio.n_paradas"])
    q = p["cabina.carga_nominal"]
    termico = virtuales.TermicoReductor()
    filas, eventos = [], []
    viajes = 0.0
    inicio_instancia = {m: 0.0 for m in MECANISMOS}
    paso = 0
    while viajes < viajes_totales:
        # --- observación con el estado actual (antes de avanzar), sobre viajes aleatorios
        obs = []
        for _ in range(viajes_observados):
            o, d = rng.choice(n_pisos, size=2, replace=False)
            carga = float(np.clip(rng.gamma(1.5, 0.25 * q / 1.5), 0, q))
            r = trac.simular_viaje(int(o), int(d), carga, dt=0.02, degr=degr)
            m = virtuales.medir_viaje(r.serie, p, degr, rng)
            crucero = m["vibracion_rms"] > 0.6 * m["vibracion_rms"].max()
            obs.append((float(m.loc[crucero, "corriente_traccion_A"].median()),
                        float(m["vibracion_rms"].quantile(0.9)), r.resumen["duracion_s"],
                        float(r.serie["p_elec_motor"].abs().mean())))
        i_med, vib_p90, dur, p_mec = np.median(np.array(obs), axis=0)
        perdidas = p_mec * (1 - r.resumen["eta_reductor"])
        temp = termico.avanzar(perdidas, 3600.0, degr)  # régimen cuasi estacionario por paso
        temp += rng.normal(0, 0.3)
        pu = puer.simular_movimiento(True, dt=0.01, degr=degr)
        mp = virtuales.medir_puerta(pu.serie, rng)
        d_ct = min(degr.danio("T05_contactores"), 1.2)
        retardo = (degr.efecto("T05_contactores", "retardo_cierre_base_s")
                   + degr.efecto("T05_contactores", "retardo_cierre_extra_s") * d_ct ** 2)
        retardo_med = float(np.median(retardo + rng.normal(0, 0.003, size=5)))
        # paradas espurias de cadena de seguridad en el paso (observable como parada inesperada)
        d4 = min(degr.danio("P04_contacto_enclavamiento"), 1.2)
        p0 = degr.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_base")
        p1 = degr.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_max")
        paradas = int(rng.poisson(viajes_por_paso * (p0 + (p1 - p0) * d4 ** 2)))

        fila = {"unidad": unidad, "paso": paso, "viajes": viajes,
                "i_trac_crucero_A": i_med, "vib_p90": vib_p90, "temp_reductor_C": temp,
                "dur_viaje_s": dur, "i_puerta_rms_A": float(np.sqrt(np.mean(mp["corriente_operador_A"] ** 2))),
                "t_apertura_s": float(mp["t"][mp["optico_puerta"]].max() - mp["t"][mp["optico_puerta"]].min()),
                "retardo_km_ms": 1000 * retardo_med, "paradas_espurias": paradas}
        for mec in MECANISMOS:
            c = degr.componentes[mec]
            fila[f"verdad_danio_{mec}"] = c.danio
            fila[f"verdad_instancia_{mec}"] = c.instancia
        filas.append(fila)

        # --- avance de exposición y degradación
        expos = {"horas_motor": viajes_por_paso * dur / 3600.0,
                 "maniobras": p["uso.maniobras_por_viaje"] * viajes_por_paso,
                 "ciclos_puerta": p["uso.ciclos_puerta_por_viaje"] * viajes_por_paso}
        degr.avanzar(expos)
        viajes += viajes_por_paso
        for mec in MECANISMOS:
            c = degr.componentes[mec]
            if c.fallado:
                eventos.append({"unidad": unidad, "mecanismo": mec, "instancia": c.instancia,
                                "viajes_inicio": inicio_instancia[mec], "viajes_fin": viajes})
                degr.sustituir(mec)
                inicio_instancia[mec] = viajes
        paso += 1
    return pd.DataFrame(filas), eventos


def _trabajo(args):
    u, semilla, viajes_totales, kw = args
    return simular_unidad(u, semilla, viajes_totales, **kw)


def simular_flota(n_unidades: int, semilla_base: int, viajes_totales: float, procesos: int = 1,
                  primera_unidad: int = 0, **kw):
    """Las unidades son independientes (semilla propia), así que el resultado no depende de `procesos`."""
    tareas = [(u, semilla_base + u, viajes_totales, kw)
              for u in range(primera_unidad, primera_unidad + n_unidades)]
    if procesos > 1:
        from multiprocessing import Pool
        with Pool(procesos) as pool:
            res = pool.map(_trabajo, tareas)
    else:
        res = [_trabajo(t) for t in tareas]
    tablas = [r[0] for r in res]
    eventos = [ev for r in res for ev in r[1]]
    return pd.concat(tablas, ignore_index=True), pd.DataFrame(eventos)


def etiquetar_rul(tabla: pd.DataFrame, eventos: pd.DataFrame, mecanismo: str) -> pd.DataFrame:
    """Añade, para el mecanismo dado, RUL verdadero en viajes por fila (solo instancias que fallaron;
    las instancias censuradas al final de la simulación quedan con RUL NaN y censura=True)."""
    t = tabla.copy()
    t["instancia"] = t[f"verdad_instancia_{mecanismo}"]
    ev = eventos[eventos["mecanismo"] == mecanismo][["unidad", "instancia", "viajes_inicio", "viajes_fin"]]
    t = t.merge(ev, on=["unidad", "instancia"], how="left")
    t["censurada"] = t["viajes_fin"].isna()
    t["edad_viajes"] = t["viajes"] - t.groupby(["unidad", "instancia"])["viajes"].transform("min")
    t["rul_viajes"] = t["viajes_fin"] - t["viajes"]
    t["trayectoria"] = t["unidad"].astype(str) + "-" + t["instancia"].astype(str)
    return t
