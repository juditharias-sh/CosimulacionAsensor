@echo off
REM Prueba automatica de la planta 3D con PLC emulado (sin CODESYS).
cd /d "%~dp0..\.."
py -m src.visualizacion.planta_3d_tiempo_real --sin-plc --viajes 3,0,5 --tiempo-max 120 --sin-panel > results\B27_log_sin_plc.txt 2>&1
timeout /t 3
