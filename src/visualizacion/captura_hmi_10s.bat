@echo off
REM Captura de pantalla completa a los 10 s (B35, Figura 3)
cd /d "%~dp0..\.."
timeout /t 10 > nul
py -c "import ctypes;ctypes.windll.shcore.SetProcessDpiAwareness(2);from PIL import ImageGrab;ImageGrab.grab().save(r'results\B35_captura_hmi_gestion.png')"
