@echo off
REM Equipo del laboratorio, 2026-12-09 (D-30). Video corto: apertura de la cadena de seguridad desde FluidSIM 6
REM durante el viaje 0 -> 5. Esperado: el PLC detecta cadena abierta en marcha (alarma b4), corta K1 y frena.
REM La planta 3D espera el archivo results\FS6_video\GRABAR para iniciar la grabacion (100 s) y los viajes.
cd /d "%~dp0..\.."
if not exist results\FS6_video mkdir results\FS6_video
start "Planta 3D" /min cmd /c "py -m src.visualizacion.FS6_planta_con_senal --senal results\FS6_video\GRABAR --grabar-s 100 --edad 1 --viajes 5,0 --tiempo-max 600 > results\FS6_log_video_cadena.txt 2>&1"
exit
