# B21b · Prueba básica de conectividad OPC DA FluidSIM ⇄ CODESYS — 2026-12-03 23:39

**Etiqueta de evidencia:** salida de cosimulación integrada (prueba de conectividad).

## Entorno
* CODESYS V3.5 SP9 Patch 1 reinstalado por la autora (se desinstaló la instalación SP15 / runtime 3.5.15.40).
* Runtime CODESYS Control Win V3 **3.5.9.10**, dispositivo SOLECITO (0001), gateway localhost:1217.
* Servidor OPC DA: `CoDeSys.OPC.DA` (WinCoDeSysOPC.exe de SP9). Configuración `C:\ProgramData\CoDeSysOPC\OPCServer.ini`: conexión `PLC_GW3`, TCP/IP a 127.0.0.1:11740.
* FluidSIM-P 4.2 (reinstalado por la autora), *Options → EasyPort/OPC/DDE → OPC mode*.
* Proyecto `B21_conectividad.project`: dispositivo actualizado de 3.5.15.40 a 3.5.9.10 para coincidir con el runtime; `GVL_IO` publicada por *Symbol configuration*.

## Montaje
| Módulo FluidSIM | Servidor | Ítem OPC | Sentido |
|---|---|---|---|
| FluidSIM In | CoDeSys.OPC.DA | `PLC_GW3.Application.GVL_IO.bSalidasFS` | PLC → FluidSIM |
| FluidSIM Out | CoDeSys.OPC.DA | `PLC_GW3.Application.GVL_IO.bEntradasFS` | FluidSIM → PLC |

Lazo eléctrico en FluidSIM: bit 0 de *FluidSIM In* cableado al bit 0 de *FluidSIM Out*. En el PLC, `bSalidasFS.0 := xCmdPython` y `xConfK1 := bEntradasFS.0` (con conteo de flancos en `diContador`).

## Resultado
| Paso | Escritura en CODESYS | bSalidasFS | bEntradasFS | xConfK1 | diContador |
|---|---|---|---|---|---|
| Inicial | — | 0 | 0 | FALSE | 0 |
| 1 | xCmdPython := TRUE | 1 | 1 | TRUE | 1 |
| 2 | xCmdPython := FALSE | 0 | 0 | FALSE | 1 |

**Aprobada:** la señal sale del PLC, atraviesa FluidSIM por OPC DA y regresa al PLC en ambos sentidos. El navegador de ítems de FluidSIM muestra las 6 variables de `GVL_IO`.
Capturas: `docs/evidencias/B21b_opcda_lazo_TRUE_codesys.jpg`, `B21b_opcda_lazo_FALSE_codesys.jpg`, `B21b_fluidsim_simulacion_opc.jpg`.

## Observaciones
* FluidSIM advierte "Lines through components" porque el cable de prueba cruza los módulos; es solo de dibujo.
* No se midió latencia del lazo (la prueba fue manual). Queda para la prueba integrada.
* Licencias: el servidor OPC de SP9 arrancó sin pedir licencia; el runtime sin licencia corre en modo demostración. Ambas condiciones se registran en `docs/INVENTARIO.md` para confirmarlas con la universidad.
