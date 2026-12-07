@echo off
REM Planta 3D en tiempo real con PLC emulado (sin CODESYS ni FluidSIM). Use el panel para llamar pisos.
cd /d "%~dp0..\.."
py -m src.visualizacion.planta_3d_tiempo_real --sin-plc
pause
