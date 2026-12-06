@echo off
REM HMI administrativa en modo demostracion (sin PLC, datos sinteticos rotulados).
cd /d "%~dp0..\.."
py -m src.hmi_admin.hmi_admin --demo --edad 3
if errorlevel 1 pause
