@echo off
REM OE4 - Monte Carlo pareado de politicas de mantenimiento (400 replicas, 5 y 10 anios, con sensibilidad).
REM Resultado en results\B29_montecarlo_<fecha>\ (LEEME.md, figuras, tablas). Tarda ~1 min.
cd /d "%~dp0..\.."
py -c "import numpy, pandas, matplotlib, yaml" 2>nul || py -m pip install numpy pandas matplotlib pyyaml
py -m src.politicas.montecarlo --sensibilidad > results\B29_log_montecarlo.txt 2>&1
type results\B29_log_montecarlo.txt
pause
