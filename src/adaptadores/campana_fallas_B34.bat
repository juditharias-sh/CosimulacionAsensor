@echo off
REM B34: campaña de fallas contra el PLC B25 en ejecución (CODESYS en RUN). Ver docstring del script.
cd /d "%~dp0..\.."
py -m src.adaptadores.campana_fallas_B34 %*
pause
