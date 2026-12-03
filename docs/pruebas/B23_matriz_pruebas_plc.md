# Bloque 2.3 — Matriz mínima de pruebas del PLC (guía §5.3)

- **Proyecto:** `codesys/B23_logica_plc.project` (CODESYS V3.5 SP9 Patch 1). Fuentes legibles: `codesys/fuentes_st/`.
- **Modo de ejecución:** simulación del editor CODESYS (En línea → Simulación), MainTask cíclica: `PLC_PRG` y luego `PRG_Pruebas`.
- **Planta:** `FB_PlantaEmulada` dentro del PLC (cabina 1 m/s, puerta 0,4/s, contactores confirman a 50 ms), con inyección de fallos.
- **Etiqueta de evidencia:** prueba de lógica PLC con planta emulada. **No** es prueba de integración con Python ni con FluidSIM (la guía §4.1 advierte que el modo Simulation no evalúa drivers ni comunicaciones).
- **Fecha:** 2026-12-03. Ejecutor: Claude por control del equipo de la autora, con autorización expresa para el bloque.

## Resultados

| # | Prueba (guía §5.3) | Qué se verifica | Corrida 1 | Corrida 2 | Evidencia |
|---|---|---|---|---|---|
| T1 | Arranque y viaje nominal | Viaje 0→3, nivelación ±0,05 m y apertura en destino | OK | OK | `aRes[1]=1` |
| T2 | Marcha pedida con puerta abierta | Llamada a otro piso con puerta abierta: ninguna orden de marcha hasta FC de puerta cerrada | OK | OK | `aRes[2]=1` |
| T3 | Obstrucción durante cierre | Reapertura, contador de reintentos +1, sin orden de cierre con obstáculo; cierre posterior a REPOSO | OK | OK | `aRes[3]=1` |
| T4 | Señales de posición contradictorias | FC abierta y cerrada a la vez → FALLO (bit 1) en ≤1 s, todas las órdenes en FALSE; recuperación con reconocimiento | **FALLA** | OK | `aRes[4]` |
| T5 | Pérdida de dato / dato congelado | Lote de planta congelado → FALLO (bit 2) | OK | OK (detección 501 ms; caducidad configurada 500 ms) | `tDeteccionDato` |
| T6 | Actuador sin confirmación | Contactor no confirma durante viaje → FALLO (bit 3), marcha cortada | OK | OK (detección 559 ms; supervisión 500 ms) | `tDeteccionKM` |
| T7 | Reinicio y reconocimiento | Reconocer con causa presente no sale de FALLO; sin causa sí; 2 s sin marcha tras reinicio | OK | OK | `aRes[7]=1` |
| T8 | Intervención de mantenimiento | Inmovilización: solicitudes descartadas, sin órdenes; retorno controlado a REPOSO | OK | OK | `aRes[8]=1` |
| — | Monitor de invariantes (toda la corrida) | Nunca: marcha con puerta no cerrada, órdenes opuestas, abrir y cerrar a la vez, abrir en movimiento, órdenes en FALLO | OK | OK | `xInvarianteOK=TRUE` |

Capturas: `codesys/capturas/B23_corrida1_resultados_T4_falla.jpg`, `B23_corrida2_resultados_T1-T7.jpg`, `B23_corrida2_resultados_T3-T8_tiempos.jpg`.

## Diagnóstico de la falla de la corrida 1 (T4)

La secuencia de prueba retiraba la causa (conflicto de finales) y pulsaba *reconocer* **en el mismo ciclo**. En el ciclo siguiente el PLC todavía evaluaba la condición de fallo con la salida de `FB_Puertas` del ciclo anterior, de modo que el reconocimiento llegó con la causa presente y fue ignorado: el PLC se quedó en FALLO. **El comportamiento del PLC es el exigido (reconocer no elimina la causa)**; el error estaba en el guion de prueba. Corrección: reconocer 200 ms después de retirar la causa (igual que T5 y T7). Se conserva la falla documentada, como pide la guía §11.2.

## Límites

- Planta emulada simplificada: no reproduce perfiles de velocidad ni tiempos reales; los tiempos de viaje no son comparables con el modelo de Python.
- Pendiente para la integración (Bloque 2.5): repetir T1–T8 con la planta de Python por OPC UA y el circuito de FluidSIM cuando haya licencia, en runtime Control Win (no en simulación), y registrar tiempos de detección incluyendo la latencia del enlace.
