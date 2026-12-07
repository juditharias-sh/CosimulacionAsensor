@echo off
REM B32: pruebas automaticas (incluye indicadores de gestion) y regeneracion de la matriz OE1.
REM Requiere pytest y openpyxl: py -m pip install -r requirements.txt
cd /d "%~dp0..\.."
echo Pruebas B32 %date% %time% > results\B32_log_pruebas.txt
py -m pytest -q tests >> results\B32_log_pruebas.txt 2>&1
py -m src.analisis.generar_matriz_oe1 >> results\B32_log_pruebas.txt 2>&1
type results\B32_log_pruebas.txt
