@echo off
REM Bloque 2.5 - integracion: planta Python en tiempo real + PLC B25 + FluidSIM (contactores K1/K2 y cadena)
REM Orden: PLC con B25 en Run -> FluidSIM con fluidsim\B25_circuito_traccion.ct simulando -> este archivo.
cd /d "%~dp0"
echo Ejecutando viajes 3,0,5,2 (unos 2 minutos)...
py planta_tiempo_real.py --viajes 3,0,5,2 --salida ..\..\results > ..\..\results\B25_log_integracion.txt 2>&1
echo.
echo Listo. Registro en results\B25_log_integracion.txt. Puede cerrar esta ventana.
pause
