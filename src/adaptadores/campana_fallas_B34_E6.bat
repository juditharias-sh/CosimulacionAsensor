@echo off
REM B34 solo escenario E6 (congelacion del PLC en marcha). 2026-12-08
cd /d "%~dp0..\.."
py -m src.adaptadores.campana_fallas_B34 --escenarios E6
pause
