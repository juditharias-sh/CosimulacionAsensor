@echo off
REM Bloque 2.1 - Prueba Python <-> CODESYS por OPC UA (sin FluidSIM, en espera de licencia)
REM Requisitos: PLC (CODESYS Control Win) encendido con la aplicacion B21_conectividad en ejecucion.
cd /d "%~dp0"
echo Instalando asyncua...
py -m pip install asyncua > B21_log_pip.txt 2>&1
echo Ejecutando prueba (unos 30 s)...
py prueba_conectividad_opcua.py --sin-fluidsim --duracion-perdida 0 --salida results > B21_log_prueba.txt 2>&1
echo.
echo Listo. Los registros quedaron en esta carpeta. Puede cerrar esta ventana.
pause
