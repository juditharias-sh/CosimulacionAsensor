@echo off
REM Equipo del laboratorio, 2026-12-09 (D-30). Video + prueba de las tres aplicaciones con FluidSIM 6 en el lazo:
REM CODESYS (B25 en Run, T_CADUCIDAD 1,5 s) + FluidSIM 6 (fluidsim\B25_circuito_traccion.prj en marcha)
REM + Python (planta 3D y HMI administrativa), sin --contactos-python. Viajes 3,0,5,2.
REM El arranque espera el archivo results\FS6_video\INICIAR (lo crea el asistente tras acomodar las ventanas).
cd /d "%~dp0..\.."
if not exist results\FS6_video mkdir results\FS6_video
if exist results\FS6_video\INICIAR del results\FS6_video\INICIAR
set EDAD=1
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad %EDAD%
echo Esperando la senal de inicio (ventanas acomodadas)...
:espera
if exist results\FS6_video\INICIAR goto inicio
timeout /t 1 > nul
goto espera
:inicio
del results\FS6_video\INICIAR
start "Grabacion" /min py -m src.visualizacion.grabar_pantalla --segundos 330 --salida results\FS6_video
py -m src.visualizacion.planta_3d_tiempo_real --edad %EDAD% --viajes 3,0,5,2 --tiempo-max 300 > results\FS6_log_video_tres_apps.txt 2>&1
echo Prueba terminada. Registro en results\FS6_log_video_tres_apps.txt
timeout /t 5
