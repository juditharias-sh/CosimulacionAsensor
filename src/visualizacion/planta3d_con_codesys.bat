@echo off
REM Planta 3D en tiempo real acoplada a CODESYS (OPC UA) y FluidSIM (via PLC).
REM Orden: PLC B25 en Run -> FluidSIM con el circuito B25 en marcha (10 s) -> este archivo.
cd /d "%~dp0..\.."
py -m src.visualizacion.planta_3d_tiempo_real
pause
