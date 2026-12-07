"""Modo sin cabeza (headless): la misma física y los mismos modelos, sin ventana, sin render y sin matplotlib.

Pensado para corridas intensivas (Monte Carlo del OE4, verificaciones masivas). Tres niveles de costo:
  1. "escenario": degradación + observables + estimación + política (sin MuJoCo). Es lo que usará el
     Monte Carlo: el desgaste y las decisiones no necesitan la física 3D.
  2. "fisica": además, cada ciclo se reproduce en MuJoCo siguiendo al modelo Python (verificación
     cruzada: error de seguimiento y tiempo de apertura medido en MuJoCo, sin imágenes).
  3. "tiempo_real": planta 3D con accionamiento, operador y PLC emulado avanzada sin esperar al reloj;
     se reporta cuántas veces más rápido que el tiempo real corre.

Uso:
  py -m src.visualizacion.headless --banco                # mide los tres niveles
  py -m src.visualizacion.headless --anios 10 --semillas 1,2,3,4 --procesos 4 --nivel escenario
Salida: results/B26_headless/<marca>.json (+ _ciclos.csv si se corren escenarios).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np


def fisica_ciclo(mundo, c, p):
    """Reproduce el viaje y la apertura del ciclo `c` en MuJoCo (sin render). → (error_max_m, t_apertura_s, saturada)."""
    h = p["edificio.altura_piso"]
    m_car = p["cabina.masa_cabina"] + c.carga_kg
    f_parada = (m_car - p["cabina.masa_contrapeso"]) * 9.81
    mundo.preparar_ciclo(c)
    mundo.colocar(c.piso_origen * h, puerta_abierta=False)
    err, t_ab, sat = 0.0, None, False
    for fase, serie in (("viaje", c.viaje), ("apertura", c.apertura)):
        dur = float(serie["t"].iloc[-1]) + 0.4
        tt = np.arange(int(dur / mundo.dt)) * mundo.dt
        ref = lambda col: np.interp(tt, serie["t"].to_numpy(), serie[col].to_numpy())
        if fase == "viaje":
            Z, V, F = ref("x"), ref("v"), ref("f_polea")
            XH = VH = FH = np.zeros_like(tt)
        else:
            Z, V, F = np.full_like(tt, c.piso_destino * h), np.zeros_like(tt), np.full_like(tt, f_parada)
            XH, VH, FH = ref("x"), ref("v"), ref("fuerza")
        objetivo = p["puertas.ancho_paso"] / 2
        for k in range(len(tt)):
            z, v, xh, f, s = mundo.paso(Z[k], V[k], F[k], XH[k], VH[k], FH[k])
            sat |= s
            if fase == "viaje":
                err = max(err, abs(z - Z[k]))
            elif t_ab is None and tt[k] > 0.2 and abs(xh - objetivo) < 0.004:
                t_ab = float(tt[k])
        if fase == "viaje":
            mundo.colocar(c.piso_destino * h, puerta_abierta=False)
    return err, (t_ab if t_ab is not None else dur), sat


def correr_escenario(semilla, anios, nivel="escenario", edad_inicial=0.0):
    """Una historia completa sin render. Devuelve filas por ciclo y el tiempo de cómputo."""
    from src.visualizacion.escenario import MECANISMOS, Escenario
    t0 = time.perf_counter()
    esc = Escenario(semilla=semilla, edad_inicial_anios=edad_inicial)
    t_ini = time.perf_counter() - t0
    mundo = None
    if nivel == "fisica":
        from src.visualizacion.mundo3d import Mundo3D
        mundo = Mundo3D(esc.p, renderizar=False)
    n = int(anios * 365 * esc.vpd / esc.vpc)
    filas = []
    t1 = time.perf_counter()
    for _ in range(n):
        c = esc.siguiente()
        fila = {"semilla": semilla, "ciclo": c.n, "dias": round(c.dias, 1), "estado": c.estado_servicio,
                "disponibilidad": round(c.disponibilidad, 6), **{f"Dest_{m[:3]}": round(c.danio_est[m], 4) for m in MECANISMOS},
                **{f"D_{m[:3]}": round(c.danio[m], 4) for m in MECANISMOS},
                **{k: v for k, v in c.contadores.items()}}
        if mundo is not None:
            e, ta, s = fisica_ciclo(mundo, c, esc.p)
            fila.update({"error_max_mm": round(1000 * e, 3), "t_apertura_mujoco_s": round(ta, 3), "saturada": int(s)})
        filas.append(fila)
    return {"semilla": semilla, "ciclos": n, "t_inicializacion_s": round(t_ini, 3),
            "t_simulacion_s": round(time.perf_counter() - t1, 3), "filas": filas}


def banco(anios_corto=0.5, segundos_rt=60.0):
    """Mide el costo de cada nivel en este equipo."""
    from src.planta import parametros
    res = {}
    r = correr_escenario(1, anios_corto, "escenario")
    res["escenario"] = {"ciclos": r["ciclos"], "s_por_ciclo": round(r["t_simulacion_s"] / r["ciclos"], 5),
                        "s_por_historia_10_anios": round(r["t_simulacion_s"] / r["ciclos"] * 365, 1),
                        "t_inicializacion_s": r["t_inicializacion_s"]}
    try:
        import mujoco  # noqa: F401
    except ImportError:
        res["fisica"] = res["tiempo_real"] = "MuJoCo no instalado"
        return res
    r = correr_escenario(1, anios_corto / 5, "fisica")
    res["fisica"] = {"ciclos": r["ciclos"], "s_por_ciclo": round(r["t_simulacion_s"] / r["ciclos"], 4),
                     "error_max_mm": max(f["error_max_mm"] for f in r["filas"])}
    from src.visualizacion.render_presentacion import Escena
    p, _ = parametros.cargar()
    esc = Escena(p, renderizar=False)
    esc.plc.solicitud[5] = True
    t0 = time.perf_counter()
    paso, hecho = 1.0, 0.0
    while hecho < segundos_rt:
        if abs(hecho - 25.0) < 1e-9:
            esc.plc.solicitud[0] = True
        esc.avanzar(paso)
        hecho += paso
    t = time.perf_counter() - t0
    res["tiempo_real"] = {"segundos_simulados": segundos_rt, "segundos_reloj": round(t, 3),
                          "veces_tiempo_real": round(segundos_rt / t, 1), "pasos_fisica_por_s": round(segundos_rt / 0.002 / t)}
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--banco", action="store_true", help="medir el rendimiento de los tres niveles")
    ap.add_argument("--nivel", choices=["escenario", "fisica"], default="escenario")
    ap.add_argument("--anios", type=float, default=10.0)
    ap.add_argument("--semillas", default="1,2,3,4")
    ap.add_argument("--procesos", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--salida", default="results/B26_headless")
    a = ap.parse_args()
    carpeta = Path(a.salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    import platform
    info = {"etiqueta_evidencia": "medición de rendimiento / corrida sin render con modelos de escenario",
            "argumentos": vars(a), "equipo": {"so": platform.platform(), "cpu": os.cpu_count(),
                                              "python": platform.python_version()}}
    if a.banco:
        info["banco"] = banco()
        print(json.dumps(info["banco"], indent=2, ensure_ascii=False))
    else:
        semillas = [int(s) for s in a.semillas.split(",")]
        t0 = time.perf_counter()
        if a.procesos > 1 and len(semillas) > 1:
            with ProcessPoolExecutor(a.procesos) as ex:
                res = list(ex.map(correr_escenario, semillas, [a.anios] * len(semillas), [a.nivel] * len(semillas)))
        else:
            res = [correr_escenario(s, a.anios, a.nivel) for s in semillas]
        total = time.perf_counter() - t0
        filas = [f for r in res for f in r["filas"]]
        with open(carpeta / f"{marca}_ciclos.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0]))
            w.writeheader(); w.writerows(filas)
        info["corrida"] = {"historias": len(res), "procesos": a.procesos, "segundos_totales": round(total, 2),
                           "segundos_por_historia": round(total / len(res), 2),
                           "disponibilidad_final": {r["semilla"]: r["filas"][-1]["disponibilidad"] for r in res}}
        print(json.dumps(info["corrida"], indent=2, ensure_ascii=False))
    (carpeta / f"{marca}.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Resultado: {(carpeta / f'{marca}.json').resolve()}")


if __name__ == "__main__":
    main()
