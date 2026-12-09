"""Planta 3D con arranque por señal, para grabar video sin intervención en pantalla (laboratorio, 2026-12-09).

Envuelve src.visualizacion.planta_3d_tiempo_real SIN modificarlo: la primera llamada de piso de la
secuencia (--viajes) espera hasta que exista el archivo indicado en --senal; en ese momento lanza
el grabador de pantalla (src.visualizacion.grabar_pantalla) y continúa con los viajes. Así se
pueden acomodar las ventanas antes de que empiecen la grabación y el movimiento.

    py -m src.visualizacion.FS6_planta_con_senal --senal results/FS6_video/GRABAR --grabar-s 120 \
        --edad 1 --viajes 3,0,5,2 --tiempo-max 300
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

from src.visualizacion import planta_3d_tiempo_real as planta


def _extraer(args, nombre, defecto):
    if nombre in args:
        i = args.index(nombre)
        valor = args[i + 1]
        del args[i:i + 2]
        return valor
    return defecto


def principal():
    args = sys.argv[1:]
    senal = Path(_extraer(args, "--senal", "results/FS6_video/GRABAR"))
    grabar_s = float(_extraer(args, "--grabar-s", "120"))
    salida = _extraer(args, "--salida-video", "results/FS6_video")
    if senal.exists():
        senal.unlink()
    original = planta.EnlaceOPCUA.llamar
    estado = {"listo": False}

    async def esperar_y_llamar(enlace, piso, actual):
        # en segundo plano: el bucle de la planta sigue enviando datos al PLC mientras se espera
        while not senal.exists():
            await asyncio.sleep(0.2)
        senal.unlink()
        subprocess.Popen([sys.executable, "-m", "src.visualizacion.grabar_pantalla",
                          "--segundos", str(grabar_s), "--salida", salida],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        await asyncio.sleep(2.0)   # el grabador arranca antes del primer movimiento
        print("Señal recibida: grabación y viajes en marcha.", flush=True)
        await original(enlace, piso, actual)

    async def llamar_con_senal(self, piso, actual):
        if not estado["listo"]:
            estado["listo"] = True
            print(f"Esperando la señal {senal} para grabar y empezar los viajes...", flush=True)
            estado["tarea"] = asyncio.create_task(esperar_y_llamar(self, piso, actual))
            return
        return await original(self, piso, actual)

    planta.EnlaceOPCUA.llamar = llamar_con_senal
    sys.argv = [sys.argv[0]] + args
    planta.main()


if __name__ == "__main__":
    principal()
