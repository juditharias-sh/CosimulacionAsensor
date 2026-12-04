@echo off
REM Muestra la direccion para abrir la HMI (WebVisu de CODESYS) desde el celular.
cd /d "%~dp0..\.."
py -c "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.connect((\"10.255.255.255\",1));ip=s.getsockname()[0];u=\"http://\"+ip+\":8080/webvisu.htm\";print(u);open(\"results/direccion_hmi_celular.txt\",\"w\").write(u+\"\n\")"
ipconfig > results\ipconfig.txt
timeout /t 8
