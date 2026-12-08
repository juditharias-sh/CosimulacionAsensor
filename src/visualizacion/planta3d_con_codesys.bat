@echo off
REM Planta 3D en tiempo real acoplada a CODESYS (OPC UA). Contactos auxiliares y cadena emulados en Python (D-19);
REM FluidSIM muestra las bobinas K1/K2 por OPC DA (solo lectura).
REM Orden: PLC B25 en Run -> FluidSIM con B25_circuito_traccion_lectura.ct en marcha -> este archivo.
cd /d "%~dp0..\.."
REM D07: la misma edad de la instalación para la planta y la HMI administrativa
set EDAD=3
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad %EDAD%
py -m src.visualizacion.planta_3d_tiempo_real --edad %EDAD% --contactos-python
pause
