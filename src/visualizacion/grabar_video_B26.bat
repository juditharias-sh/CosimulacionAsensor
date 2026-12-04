@echo off
REM B26 - graba el video completo de 10 anos simulados (tarda alrededor de 1 hora; ~8 min de video).
cd /d "%~dp0..\.."
if not exist results\B26_simulacion_3d mkdir results\B26_simulacion_3d
py -m src.visualizacion.simulacion_3d --anios 10 --acelerar 12 --fps 20 --video results\B26_simulacion_3d\B26_simulacion_10anios.mp4 > results\B26_simulacion_3d\log_video_10anios.txt 2>&1
echo Listo. Ver results\B26_simulacion_3d\
pause
