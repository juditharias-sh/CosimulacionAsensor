@echo off
REM HMI administrativa (PC, solo lectura) conectada a CODESYS por OPC UA. Requiere el PLC B25 en Run.
cd /d "%~dp0..\.."
py -m src.hmi_admin.hmi_admin --edad 3
if errorlevel 1 pause
