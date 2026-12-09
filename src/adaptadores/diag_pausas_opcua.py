"""Diagnóstico de pausas en el enlace OPC UA con CODESYS (equipo del laboratorio, 2026-12-09).

Repite cada 50 ms el mismo par lectura/escritura que hace la planta 3D, sin MuJoCo ni ventanas,
y registra cuánto tarda cada operación y el estado del PLC.
Escribe solo GVL_Planta.udiIdLote (lote creciente), como la planta; no da órdenes.

    py -m src.adaptadores.diag_pausas_opcua --duracion 90

Salida: results/diag_pausas_<marca>/{ciclos.csv, resumen.json}
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import json
import statistics
import time
from pathlib import Path

from src.visualizacion.planta_3d_tiempo_real import EnlaceOPCUA

DT = 0.05


async def main(a):
    carpeta = Path(a.salida) / f"diag_pausas_{dt.datetime.now():%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True, exist_ok=True)
    enlace = EnlaceOPCUA(a.url)
    t_ini = time.perf_counter()
    await enlace.abrir()
    print(f"Conectado en {time.perf_counter() - t_ini:.2f} s. Midiendo {a.duracion:.0f} s...", flush=True)
    filas, lote = [], 0
    o = await enlace.leer(DT)
    t0 = time.perf_counter()
    t_prev = t0
    while time.perf_counter() - t0 < a.duracion:
        ti = time.perf_counter()
        o = await enlace.leer(DT)
        tl = time.perf_counter()
        lote += 1
        await enlace.escribir({"GVL_Planta.udiIdLote": lote})
        te = time.perf_counter()
        filas.append([round(ti - t0, 3), round((ti - t_prev) * 1000, 1), round((tl - ti) * 1000, 1),
                      round((te - tl) * 1000, 1), int(o["GVL_Ordenes.iEstado"]), int(o["GVL_HMI.dwAlarmas"])])
        t_prev = ti
        await asyncio.sleep(max(0.0, DT - (time.perf_counter() - ti)))
    await enlace.cerrar()
    with open(carpeta / "ciclos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "periodo_ms", "lectura_ms", "escritura_ms", "estado_plc", "alarmas"])
        w.writerows(filas)
    per = [f[1] for f in filas[1:]]
    lec = [f[2] for f in filas]
    esc = [f[3] for f in filas]
    pausas = [(f[0], f[1], f[2], f[3]) for f in filas[1:] if f[1] > 300]
    res = {
        "ciclos": len(filas),
        "periodo_ms": {"mediana": statistics.median(per), "max": max(per)},
        "lectura_ms": {"mediana": statistics.median(lec), "max": max(lec)},
        "escritura_ms": {"mediana": statistics.median(esc), "max": max(esc)},
        "pausas_mayores_300ms": [dict(t=p[0], periodo_ms=p[1], lectura_ms=p[2], escritura_ms=p[3])
                                 for p in pausas],
    }
    (carpeta / "resumen.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    print(f"Registro en {carpeta.resolve()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="opc.tcp://localhost:4840")
    ap.add_argument("--duracion", type=float, default=90)
    ap.add_argument("--salida", default="results")
    asyncio.run(main(ap.parse_args()))
