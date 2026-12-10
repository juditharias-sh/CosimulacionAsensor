@echo off
REM Equipo del laboratorio, 2026-12-09 (D-30). Video corto: apertura de la cadena de seguridad desde FluidSIM 6
REM durante el viaje 0 -> 5. Esperado: el PLC detecta cadena abierta en marcha (alarma b4), corta K1 y frena.
REM El arranque espera el archivo results\FS6_video\INICIAR (lo crea el asistente tras acomodar las ventanas).
cd /d "%~dp0..\.."
if not exist results\FS6_video mkdir results\FS6_video
if exist results\FS6_video\INICIAR del results\FS6_video\INICIAR
echo Esperando la senal de inicio (ventanas acomodadas)...
:espera
if exist results\FS6_video\INICIAR goto inicio
timeout /t 1 > nul
goto espera
:inicio
del results\FS6_video\INICIAR
start "Grabacion" /min py -m src.visualizacion.grabar_pantalla --segundos 100 --salida results\FS6_video
py -m src.visualizacion.planta_3d_tiempo_real --edad 1 --viajes 5,0 --tiempo-max 90 > results\FS6_log_video_cadena.txt 2>&1
echo Prueba terminada. Registro en results\FS6_log_video_cadena.txt
timeout /t 5
