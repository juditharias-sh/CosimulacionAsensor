@echo off
REM Prueba conjunta: planta 3D con PLC emulado (abre el visor ~1 min), banco sin render y fotos 1080p.
cd /d "%~dp0..\.."
if not exist results\B26_presentacion mkdir results\B26_presentacion
if not exist results\B26_headless mkdir results\B26_headless
echo 1/3 Planta 3D en tiempo real con PLC emulado...
py -m src.visualizacion.planta_3d_tiempo_real --sin-plc --viajes 3,0,5 --tiempo-max 120 --sin-panel > results\B27_log_sin_plc.txt 2>&1
echo 2/3 Banco sin render...
py -m src.visualizacion.headless --banco > results\B26_headless\log_banco.txt 2>&1
echo 3/3 Fotos 1080p...
py -m src.visualizacion.render_presentacion --solo fotos > results\B26_presentacion\log_fotos.txt 2>&1
echo Listo.
timeout /t 5
