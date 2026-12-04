@echo off
REM B26 - simulacion animada 3D en ventana (10 anos simulados). Cerrar la ventana para terminar.
cd /d "%~dp0..\.."
py -m src.visualizacion.simulacion_3d --anios 10 --acelerar 6 --fps 20
pause
