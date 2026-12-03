# Inventario del entorno (guía técnica §4.1)

Fecha del inventario: 2026-12-03. Método: listado de aplicaciones instaladas y ventanas "Acerca de" en el equipo de trabajo (Windows).
Estados: **Instalado** / **Licencia** / **Probado** se registran por separado.

| Componente | Versión | Instalado | Licencia | Probado | Evidencia |
|---|---|---|---|---|---|
| CODESYS Development System | V3.5 SP9 Patch 1 | Sí | Declarada autorizada por la autora (2026-12-03); falta captura del gestor de licencias | No | Página de inicio de CODESYS (captura pendiente de guardar en `codesys/capturas/`) |
| CODESYS Development System | V3.5 SP15 Patch 4 | Sí | No se usará en el proyecto | No | Listado de aplicaciones |
| CODESYS Control Win V3 (SoftPLC) | Por verificar | Sí | Por verificar (licenciado o modo demo) | No | Listado de aplicaciones |
| CODESYS Gateway V3 | Por verificar | Sí | No requiere | No | Listado de aplicaciones |
| CODESYS Control Win V3 (runtime en uso) | 3.5.15.40 (dispositivo SOLECITO) | Sí | Por verificar (licenciado o modo demo) | Sí: aplicación B21 descargada y en ejecución con IDE SP9 (2026-12-03) | `codesys/capturas/B21_*.jpg` |
| CODESYS OPC Server V3 (WinCoDeSysOPC.exe) / OPC Configurator | Por verificar | Sí (carpeta de SP15) | **No**: al arrancar exige licencia CodeMeter 101597:8772 o CodeMeterAct 5000304:8772 ("CmContainer Entry not found, Error 200") | Falla al iniciar (2026-12-03) | Captura del mensaje "Start Error" |
| FluidSIM Pneumatics | 4.2p/1.67 (inglés) | Sí | Declarada autorizada por la autora (2026-12-03); falta captura | No | Ventana "About FluidSIM" |
| Python | 3.14.7 (64 bits) + asyncua 2.1.0 | Sí | Libre | Sí: cliente OPC UA contra Control Win (2026-12-03) | `results/B21_20261203_180503/` |
| Git | Git Bash / CMD / GUI | Sí | Libre | No | Listado de aplicaciones |

## Capacidades observadas en FluidSIM 4.2
- Bibliotecas: Pneumatic, Electrical controls (Actuators: Solenoid, DC Motor; Power Supply; Measuring instruments and Sensors; Relays; Switches; Controller; Ladder Symbols), Digital Technique, EasyPort/OPC/DDE, GRAFCET.
- Comunicación externa: modo OPC (cliente OPC DA) o DDE, configurable en *Options → EasyPort/OPC/DDE Connection*. No ofrece OPC UA.

## Pendientes
- [ ] Captura del estado de licencias de CODESYS SP9 y del runtime.
- [ ] Confirmar servidor OPC DA utilizable con el runtime de SP9.
- [ ] Versión exacta de Control Win, Gateway y OPC Server.
- [ ] Bibliotecas Python efectivamente probadas (`requirements.txt` fijado tras la prueba).
