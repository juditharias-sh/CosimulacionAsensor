# B21c · Lazo completo Python ⇄ CODESYS ⇄ FluidSIM — 2026-12-04 00:09

**Etiqueta de evidencia:** salida de cosimulación integrada. **Resultado: APROBADA** (10/10 confirmaciones).

## Cadena probada
Python escribe `GVL_IO.xCmdPython` por **OPC UA** → el PLC copia el valor en `bSalidasFS.0` → FluidSIM lo lee por **OPC DA** (módulo *FluidSIM In*) → un cable en el circuito lo devuelve al módulo *FluidSIM Out* → FluidSIM escribe `bEntradasFS.0` por **OPC DA** → el PLC calcula `xConfK1` y cuenta flancos en `diContador` → Python lee `xConfK1` por **OPC UA**.

## Entorno
| Elemento | Versión / ajuste |
|---|---|
| CODESYS IDE | V3.5 SP9 Patch 1 |
| Runtime | CODESYS Control Win V3 3.5.9.10 (SOLECITO) |
| Servidor OPC UA | integrado en el runtime, `opc.tcp://localhost:4840` |
| Servidor OPC DA | `CoDeSys.OPC.DA` (OPC Server de SP9), conexión `PLC_GW3` |
| FluidSIM | 4.2 (Pneumatics, EN), *OPC mode*, *Enable event buffer* **desactivado** |
| Circuito | `fluidsim/B21_lazo_opc_codesys.ct` |
| Proyecto PLC | `codesys/B21_conectividad.project` (`bEntradasFS : INT`) |
| Cliente | Python 3.14.7 + asyncua 2.1.0, `src/adaptadores/prueba_conectividad_opcua.py` vía `ejecutar_prueba_tres_apps.bat` |

## Resultado (corrida `B21_20261204_000926`)
| Rep. | Orden | Confirmado | Latencia ida y vuelta (ms) | diContador |
|---|---|---|---|---|
| 0 | TRUE / FALSE | sí / sí | 294.9 / 185.6 | 4 |
| 1 | TRUE / FALSE | sí / sí | 326.0 / 125.5 | 5 |
| 2 | TRUE / FALSE | sí / sí | 109.8 / 120.9 | 6 |
| 3 | TRUE / FALSE | sí / sí | 155.8 / 140.3 | 7 |
| 4 | TRUE / FALSE | sí / sí | 123.5 / 172.0 | 8 |

Latencia 109.8–326.0 ms (incluye el ciclo de actualización del OPC DA de 200 ms y el paso de simulación de FluidSIM). El contador sube exactamente una vez por orden: no hay flancos perdidos ni duplicados. Calidad OPC UA "Good" en todas las lecturas.

Registros: `results/B21c_tres_apps_20261204_000926/` (eventos.jsonl, manifiesto.json, consola.txt).

## Intentos fallidos antes de la aprobación (se conservan en `Documentos\TESIS\results\`)
| Corrida | Síntoma | Causa encontrada |
|---|---|---|
| B21_20261203_234838 | Python ⇄ PLC bien; FluidSIM no devolvía el bit | El circuito guardado no conservó el cable de lazo |
| B21_20261203_235045 | Igual | FluidSIM no guarda el *OPC mode* al cerrarse (volvió a EasyPort); además el ítem del módulo *Out* había sido escrito a mano |
| B21_20261204_000150 | Igual, y error "Sync Write: the server cannot convert the data…" | El módulo *Out* conservaba un tipo de dato incompatible; tras descargar el PLC el servidor OPC DA reconectó y el ítem quedó obsoleto |
| primera corrida tras el arreglo | Repeticiones 0–2 fallaron, 3–4 aprobaron | FluidSIM acababa de arrancar la simulación |

## Procedimiento que funciona (orden obligatorio)
1. Encender el PLC (Start PLC) y, en CODESYS, iniciar sesión, descargar y poner en Run **antes** de abrir FluidSIM. Si se vuelve a descargar el PLC, cerrar y abrir FluidSIM.
2. FluidSIM: *Options → EasyPort/OPC/DDE → OPC mode* y desmarcar *Enable event buffer*; *Options → Save Settings Now* y activar *Save Settings on Exit*.
3. Abrir `fluidsim/B21_lazo_opc_codesys.ct` (*File → Previously opened files*). Si algún módulo muestra "EasyPort1…", reconfigurarlo con **Browse** (servidor y luego ítem); no escribir el ítem a mano.
4. Iniciar la simulación (aceptar el aviso "Lines through components", que es solo de dibujo) y esperar unos 10 s.
5. Doble clic en `src\adaptadores\ejecutar_prueba_tres_apps.bat`.

`src\adaptadores\reiniciar_servidor_opc.bat` cierra el servidor OPC DA si queda colgado (usar con FluidSIM cerrado).
