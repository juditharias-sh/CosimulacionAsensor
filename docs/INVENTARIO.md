# Inventario del entorno (guía técnica §4.1)

Fecha del inventario: 2026-12-03. Método: listado de aplicaciones instaladas y ventanas "Acerca de" en el equipo de trabajo (Windows).
Estados: **Instalado** / **Licencia** / **Probado** se registran por separado.

| Componente | Versión | Instalado | Licencia | Probado | Evidencia |
|---|---|---|---|---|---|
| CODESYS Development System | V3.5 SP9 Patch 1 | Sí | Declarada autorizada por la autora (2026-12-03); falta captura del gestor de licencias | No | Página de inicio de CODESYS (captura pendiente de guardar en `codesys/capturas/`) |
| CODESYS Development System | V3.5 SP15 Patch 4 | **Desinstalado por la autora (2026-12-03, 23:30)** junto con su runtime 3.5.15.40 y su OPC Server | — | No | Listado de aplicaciones |
| CODESYS Control Win V3 (SoftPLC) | Por verificar | Sí | Por verificar (licenciado o modo demo) | No | Listado de aplicaciones |
| CODESYS Gateway V3 | Por verificar | Sí | No requiere | No | Listado de aplicaciones |
| CODESYS Control Win V3 (runtime en uso) | **3.5.9.10** (SP9, dispositivo SOLECITO 0001) — antes 3.5.15.40 | Sí | Por verificar: sin licencia, Control Win funciona en modo demostración con parada periódica; confirmar con la universidad | Sí: B21 descargada y en ejecución (2026-12-03 23:35) | `docs/evidencias/B21b_*.jpg` |
| CODESYS OPC Server V3 (WinCoDeSysOPC.exe) de SP15 | 3.5.15.40 | Desinstalado | **No**: al arrancar exigía licencia CodeMeter 101597:8772 / CodeMeterAct 5000304:8772 | Fallaba al iniciar (2026-12-03) | `docs/evidencias/B21_opc_da_start_error_licencia.png` |
| CODESYS OPC Server V3 (WinCoDeSysOPC.exe) de SP9 + OPC Configurator | El incluido en SP9 Patch 1 (`C:\Program Files (x86)\3S CODESYS\CODESYS OPC Server 3`) | Sí | Arranca **sin** mensaje de licencia ni de demostración; las condiciones de licencia de esa versión se deben confirmar con la universidad | **Sí**: lazo FluidSIM ⇄ CODESYS verificado (2026-12-03 23:39) | `docs/pruebas/B21b_lazo_opcda_fluidsim.md` |
| FluidSIM Pneumatics | 4.2p/1.67 (inglés) | Sí | Declarada autorizada por la autora (2026-12-03); falta captura | No | Ventana "About FluidSIM" |
| Python | 3.14.7 (64 bits) + asyncua 2.1.0 | Sí | Libre | Sí: cliente OPC UA contra Control Win 3.5.15.40 (2026-12-03) y 3.5.9.10 en el lazo de tres aplicaciones (2026-12-04) | `results/B21_20261203_180503/`, `results/B21c_tres_apps_20261204_000926/` |
| Git | Git Bash / CMD / GUI | Sí | Libre | No | Listado de aplicaciones |

## Capacidades observadas en FluidSIM 4.2
- Bibliotecas: Pneumatic, Electrical controls (Actuators: Solenoid, DC Motor; Power Supply; Measuring instruments and Sensors; Relays; Switches; Controller; Ladder Symbols), Digital Technique, EasyPort/OPC/DDE, GRAFCET.
- Comunicación externa: modo OPC (cliente OPC DA) o DDE, configurable en *Options → EasyPort/OPC/DDE Connection*. No ofrece OPC UA.

## Pendientes
- [ ] Captura del estado de licencias de CODESYS SP9 y del runtime.
- [x] Confirmar servidor OPC DA utilizable con el runtime de SP9 (2026-12-03 23:39).
- [ ] Versión exacta de Control Win, Gateway y OPC Server.
- [ ] Bibliotecas Python efectivamente probadas (`requirements.txt` fijado tras la prueba).
