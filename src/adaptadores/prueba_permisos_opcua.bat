@echo off
REM B36: permisos del servidor OPC UA (PLC B25 en RUN)
cd /d "%~dp0..\.."
py -m src.adaptadores.prueba_permisos_opcua
pause
