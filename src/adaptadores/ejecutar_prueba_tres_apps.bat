@echo off
REM Prueba B21c - lazo completo Python -> CODESYS -> FluidSIM -> CODESYS -> Python
REM Requisitos: PLC encendido con B21_conectividad en ejecucion y FluidSIM en simulacion
REM con el circuito fluidsim\B21_lazo_opc_codesys.ct (modulos In/Out en OPC mode).
cd /d "%~dp0"
echo Ejecutando prueba de las tres aplicaciones (unos 30 s)...
py prueba_conectividad_opcua.py --duracion-perdida 0 --repeticiones 5 --salida ..\..\results > ..\..\results\B21c_log_tres_apps.txt 2>&1
echo.
echo Listo. Registro en results\B21c_log_tres_apps.txt. Puede cerrar esta ventana.
pause
