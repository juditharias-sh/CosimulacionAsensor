@echo off
REM Prueba B28 de las tres aplicaciones (D-19): CODESYS (PLC B25 en Run) + FluidSIM (circuito de lectura en marcha)
REM + Python (planta 3D con contactos emulados) + HMI administrativa + HMI del celular.
REM Orden: PLC en Run -> FluidSIM con B25_circuito_traccion_lectura.ct en marcha -> este archivo.
cd /d "%~dp0..\.."
REM D07: misma edad para planta y HMI. D-27: 1 año (con 3 los rodillos ya fallaron en el calentamiento)
set EDAD=1
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad %EDAD%
timeout /t 4 > nul
py -m src.visualizacion.planta_3d_tiempo_real --edad %EDAD% --contactos-python --viajes 3,0,5,2 --tiempo-max 300 > results\B28_log_prueba.txt 2>&1
echo Prueba terminada. Registro en results\B28_log_prueba.txt
timeout /t 5
