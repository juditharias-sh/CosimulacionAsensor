@echo off
REM Descarga Lenze-GD (4,2 GB) a data\originales y verifica MD5. Registro en data\catalogo\lenze_descarga.log
cd /d "%~dp0"
py src\datos\descargar_lenze.py
echo.
echo Proceso terminado. Puede cerrar esta ventana.
pause
