@echo off
REM Diagnostico de pausas (equipo del laboratorio, 2026-12-09). Con el PLC en Run y FluidSIM en marcha.
REM 1) solo enlace OPC UA, sin ventanas (90 s)  2) planta 3D sin PLC y sin panel (90 s)
cd /d "%~dp0..\.."
set LOG=results\diag_pausas_log2.txt
echo ==== %date% %time% 1) enlace OPC UA > %LOG%
py -m src.adaptadores.diag_pausas_opcua --duracion 90 >> %LOG% 2>&1
echo ==== %date% %time% 2) planta 3D sin PLC y sin panel >> %LOG%
py -m src.visualizacion.planta_3d_tiempo_real --sin-plc --sin-panel --edad 1 --viajes 3,0,5 --tiempo-max 90 >> %LOG% 2>&1
echo FIN >> %LOG%
