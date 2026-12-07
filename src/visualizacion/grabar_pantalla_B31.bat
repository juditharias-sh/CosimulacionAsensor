@echo off
REM B31 - graba la pantalla durante la demostracion de la cosimulacion (6 min por defecto).
REM Para detener antes: crear el archivo results\B31_video\DETENER
cd /d "%~dp0..\.."
if not exist results\B31_video mkdir results\B31_video
py -m src.visualizacion.grabar_pantalla --segundos 420 > results\B31_video\log_grabacion.txt 2>&1
echo Listo. Ver results\B31_video\
