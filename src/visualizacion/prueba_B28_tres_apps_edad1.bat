@echo off
REM Variante de prueba_B28_tres_apps.bat con edad 1 anio (2026-12-08). Con edad 3 y semilla 7 los rodillos
REM ya fallaron en el calentamiento sin mantenimiento y el PLC detecta, correctamente, puerta fuera de tiempo.
cd /d "%~dp0..\.."
set EDAD=1
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad %EDAD%
timeout /t 4 > nul
py -m src.visualizacion.planta_3d_tiempo_real --edad %EDAD% --contactos-python --viajes 3,0,5,2 --tiempo-max 300 > results\B28_log_prueba_edad1.txt 2>&1
echo Prueba terminada. Registro en results\B28_log_prueba_edad1.txt
timeout /t 5
