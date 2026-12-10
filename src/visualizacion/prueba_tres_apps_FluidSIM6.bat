@echo off
REM Prueba de las tres aplicaciones en el equipo con licencias (2026-12-09):
REM CODESYS (PLC B25 en Run) + FluidSIM 6 (fluidsim\B25_circuito_traccion.ct en marcha, modulos In y Out por OPC)
REM + Python (planta 3D y HMI administrativa). SIN --contactos-python: la confirmacion de K1/K2 y la cadena
REM de seguridad las escribe FluidSIM en GVL_FS.iEntradasFS (se levanta la solucion temporal D-19).
REM Orden: PLC en Run -> FluidSIM con el circuito en marcha -> este archivo.
cd /d "%~dp0..\.."
set EDAD=1
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad %EDAD%
timeout /t 4 > nul
py -m src.visualizacion.planta_3d_tiempo_real --edad %EDAD% --viajes 3,0,5,2 --tiempo-max 300 > results\FS6_log_tres_apps.txt 2>&1
echo Prueba terminada. Registro en results\FS6_log_tres_apps.txt
timeout /t 5
