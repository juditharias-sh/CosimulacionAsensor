@echo off
REM Equipo del laboratorio, 2026-12-09 (D-30). Video + prueba de las tres aplicaciones con FluidSIM 6 en el lazo.
REM Todo arranca minimizado; la planta 3D espera el archivo results\FS6_video\GRABAR para iniciar la
REM grabacion (120 s) y los viajes 3,0,5,2 (lo crea el asistente tras acomodar las ventanas).
cd /d "%~dp0..\.."
if not exist results\FS6_video mkdir results\FS6_video
set EDAD=1
start "HMI administrativa" /min py -m src.hmi_admin.hmi_admin --edad %EDAD%
timeout /t 3 > nul
start "Planta 3D" /min cmd /c "py -m src.visualizacion.FS6_planta_con_senal --senal results\FS6_video\GRABAR --grabar-s 120 --edad %EDAD% --viajes 3,0,5,2 --tiempo-max 600 > results\FS6_log_video_tres_apps.txt 2>&1"
exit
