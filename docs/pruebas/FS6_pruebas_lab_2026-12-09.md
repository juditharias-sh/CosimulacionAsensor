# Pruebas con FluidSIM 6 en el equipo con licencias, 9 de diciembre de 2026

Equipo del laboratorio UTBPSP1102EP-06 (Windows 11): FluidSIM 6, CODESYS V3.5 SP9 Patch 1 con CODESYS Control Win V3 3.5.9.10, servidor OPC DA de CODESYS SP9, Python 3.11.9 (numpy 2.4.6, scipy 1.15.2, pandas 3.1.2, matplotlib 3.10.1, asyncua, mujoco 4.1.0, scikit-learn 1.9.1). Decisión D-30.

| Prueba | Configuración | Resultado | Registro |
|---|---|---|---|
| Entorno Python | `preparar_python_lab.bat` | 70/70 pruebas automáticas | `results/preparar_python_lab.txt` |
| Lectura PLC → FluidSIM 6 | Planta emulada en el PLC (`xModoPrueba`), llamada al piso 3 | Bobina K1 energizada en FluidSIM (bit 0) | Observación en pantalla |
| Escritura FluidSIM 6 → PLC | Módulo *FluidSIM Out* → `GVL_FS.iEntradasFS` | 4 en reposo (cadena), 6 con K2 + cadena; sin "Sync Write" | Observación en CODESYS en línea |
| Tres aplicaciones, caducidad 500 ms | `prueba_tres_apps_FluidSIM6.bat`, sin `--contactos-python` | No aprobada por dato caducado: 2 viajes en la primera corrida (interrumpida) y 0 en la segunda; contactor confirmado por FluidSIM en 187–188 ms | `results/FS6_log_tres_apps.txt`, `B27_planta3d_20261209_120022`, `_120333` |
| Diagnóstico de pausas | `src/adaptadores/diag_pausas_FS6.bat` | OPC UA sin pausas (1 455 ciclos); planta 3D sin PLC con pausas de hasta 1,05 s, también sin panel | `results/diag_pausas_*`, `B27_planta3d_20261209_122434`, `_123002` |
| Tres aplicaciones, caducidad 1 500 ms (aprobada) | `FS6_video_tres_apps.bat` (con grabación) | 4/4 viajes, nivelación ≤ 8,20 mm, confirmación 94–266 ms, 0 alarmas, sin violación de invariantes; pausa máxima 0,22 s | `results/FS6_log_video_tres_apps.txt`, `B27_planta3d_20261209_132233` |

Videos: grabados por la autora en el equipo del laboratorio (video 1, tres aplicaciones; video 2, apertura de la cadena de seguridad desde FluidSIM). La grabación automática `results/FS6_video/B31_cosimulacion_20261209_132233.mp4` no se versiona porque muestra ventanas ajenas a la prueba.
