@echo off
REM Planta 3D en tiempo real acoplada a CODESYS (OPC UA). Contactos auxiliares y cadena emulados en Python (D-19);
REM FluidSIM muestra las bobinas K1/K2 por OPC DA (solo lectura).
REM Orden: PLC B25 en Run -> FluidSIM con B25_circuito_traccion_lectura.ct en marcha -> este archivo.
cd /d "%~dp0..\.."
start "HMI administrativa" py -m src.hmi_admin.hmi_admin --edad 3
py -m src.visualizacion.planta_3d_tiempo_real --contactos-python
pause
