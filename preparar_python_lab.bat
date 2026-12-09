@echo off
REM Prueba en el equipo con licencias (laboratorio, 2026-12-09):
REM instala las librerias de Python que usan la planta 3D, la HMI administrativa y el enlace OPC UA,
REM y deja un registro con versiones en results\preparar_python_lab.txt
cd /d "%~dp0"
set LOG=results\preparar_python_lab.txt
echo ==== %date% %time% > %LOG%
where py >> %LOG% 2>&1
where python >> %LOG% 2>&1
py --version >> %LOG% 2>&1
echo Instalando librerias (puede tardar unos minutos)...
py -m pip install --user --upgrade pip >> %LOG% 2>&1
py -m pip install --user numpy scipy pandas matplotlib pyyaml pytest asyncua openpyxl mujoco imageio imageio-ffmpeg pillow scikit-learn >> %LOG% 2>&1
echo ==== Verificacion >> %LOG%
py -c "import sys,numpy,scipy,pandas,matplotlib,yaml,asyncua,openpyxl,mujoco,imageio,PIL,sklearn;print('Python',sys.version);[print(m.__name__,getattr(m,'__version__','?')) for m in (numpy,scipy,pandas,matplotlib,yaml,openpyxl,mujoco,imageio,PIL,sklearn)];print('asyncua OK')" >> %LOG% 2>&1
echo ==== Pruebas del modelo >> %LOG%
py -m pytest -q tests >> %LOG% 2>&1
echo FIN >> %LOG%
echo Listo. Registro en %LOG%
timeout /t 5
