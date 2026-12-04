@echo off
REM B26 - instala MuJoCo y dependencias, y graba una prueba de 1 ano simulado (video).
cd /d "%~dp0..\.."
if not exist results\B26_simulacion_3d mkdir results\B26_simulacion_3d
echo Instalando MuJoCo y dependencias (solo la primera vez)...
py -m pip install --upgrade mujoco numpy pandas scipy matplotlib pyyaml scikit-learn imageio imageio-ffmpeg > results\B26_simulacion_3d\log_instalacion.txt 2>&1
echo Grabando prueba de 1 ano simulado...
py -m src.visualizacion.simulacion_3d --anios 1 --acelerar 8 --fps 20 --video results\B26_simulacion_3d\B26_prueba_1anio.mp4 > results\B26_simulacion_3d\log_prueba.txt 2>&1
echo Listo. Ver results\B26_simulacion_3d\
pause
