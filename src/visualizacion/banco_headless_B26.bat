@echo off
REM Mide el rendimiento sin render (escenario, fisica MuJoCo y planta en tiempo real acelerada).
cd /d "%~dp0..\.."
if not exist results\B26_headless mkdir results\B26_headless
py -m src.visualizacion.headless --banco > results\B26_headless\log_banco.txt 2>&1
timeout /t 3
