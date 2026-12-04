@echo off
REM Prueba automatica B27: secuencia de llamadas 3,0,5,2 con la planta 3D. Requiere PLC B25 en Run y FluidSIM en marcha.
cd /d "%~dp0..\.."
py -m src.visualizacion.planta_3d_tiempo_real --viajes 3,0,5,2 --tiempo-max 240 --sin-panel > results\B27_log_prueba.txt 2>&1
timeout /t 3
