@echo off
REM Cierra el servidor OPC DA de CODESYS (WinCoDeSysOPC.exe) para que FluidSIM lo vuelva a abrir limpio.
REM Usar con FluidSIM cerrado. No requiere permisos de administrador si el proceso es del usuario.
taskkill /im WinCoDeSysOPC.exe /f > "%~dp0..\..\results\log_reinicio_opc.txt" 2>&1
tasklist /fi "imagename eq WinCoDeSysOPC.exe" >> "%~dp0..\..\results\log_reinicio_opc.txt" 2>&1
