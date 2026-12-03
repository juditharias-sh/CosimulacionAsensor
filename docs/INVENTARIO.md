# Inventario del entorno (guía técnica §4.1)

Fecha del inventario: 2026-12-03. Método: listado de aplicaciones instaladas y ventanas "Acerca de" en el equipo de trabajo (Windows).
Estados: **Instalado** / **Licencia** / **Probado** se registran por separado.

| Componente | Versión | Instalado | Licencia | Probado | Evidencia |
|---|---|---|---|---|---|
| CODESYS Development System | V3.5 SP9 Patch 1 | Sí | Declarada autorizada por la autora (2026-12-03); falta captura del gestor de licencias | No | Página de inicio de CODESYS (captura pendiente de guardar en `codesys/capturas/`) |
| CODESYS Development System | V3.5 SP15 Patch 4 | Sí | No se usará en el proyecto | No | Listado de aplicaciones |
| CODESYS Control Win V3 (SoftPLC) | Por verificar | Sí | Por verificar (licenciado o modo demo) | No | Listado de aplicaciones |
| CODESYS Gateway V3 | Por verificar | Sí | No requiere | No | Listado de aplicaciones |
| CODESYS OPC Server V3 / OPC Configurator | Por verificar | Sí (carpeta de SP15) | Por verificar | No | Pendiente: confirmar disponibilidad con SP9 |
| FluidSIM Pneumatics | 4.2p/1.67 (inglés) | Sí | Declarada autorizada por la autora (2026-12-03); falta captura | No | Ventana "About FluidSIM" |
| Python | 3.14 (64 bits) | Sí | Libre | No | Listado de aplicaciones |
| Git | Git Bash / CMD / GUI | Sí | Libre | No | Listado de aplicaciones |

## Capacidades observadas en FluidSIM 4.2
- Bibliotecas: Pneumatic, Electrical controls (Actuators: Solenoid, DC Motor; Power Supply; Measuring instruments and Sensors; Relays; Switches; Controller; Ladder Symbols), Digital Technique, EasyPort/OPC/DDE, GRAFCET.
- Comunicación externa: modo OPC (cliente OPC DA) o DDE, configurable en *Options → EasyPort/OPC/DDE Connection*. No ofrece OPC UA.

## Pendientes
- [ ] Captura del estado de licencias de CODESYS SP9 y del runtime.
- [ ] Confirmar servidor OPC DA utilizable con el runtime de SP9.
- [ ] Versión exacta de Control Win, Gateway y OPC Server.
- [ ] Bibliotecas Python efectivamente probadas (`requirements.txt` fijado tras la prueba).
