@echo off
REM Captura fija de la pantalla completa (verificacion antes de grabar)
cd /d "%~dp0..\.."
py -c "import ctypes;ctypes.windll.shcore.SetProcessDpiAwareness(2);from PIL import ImageGrab;ImageGrab.grab().save(r'results\B31_video\captura_prueba.png')"
