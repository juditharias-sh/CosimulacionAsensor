@echo off
REM Fotos 1080p por camara y clips de presentacion (results\B26_presentacion). Tarda unos minutos.
cd /d "%~dp0..\.."
if not exist results\B26_presentacion mkdir results\B26_presentacion
py -m src.visualizacion.render_presentacion > results\B26_presentacion\log_render.txt 2>&1
echo Listo. Ver results\B26_presentacion
timeout /t 5
