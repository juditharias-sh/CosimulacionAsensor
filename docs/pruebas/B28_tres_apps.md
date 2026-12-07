# B28 · Prueba integrada CODESYS + FluidSIM + Python con HMI dual — 2026-12-06 13:23

**Etiqueta de evidencia:** salida de cosimulación integrada (datos simulados). **Resultado: APROBADA.**

## Configuración
| Elemento | Ajuste |
|---|---|
| PLC | CODESYS Control Win V3 3.5.9.10, proyecto `codesys/B25_integracion.project`, `xModoPrueba = FALSE` (planta externa) |
| Planta | `py -m src.visualizacion.planta_3d_tiempo_real --contactos-python --viajes 3,0,5,2` (MuJoCo, física a 2 ms, E/S a 50 ms) |
| FluidSIM | `fluidsim/B25_circuito_traccion_lectura.ct` en OPC mode, solo lectura de `bSalidasFS` (bobinas K1/K2) — D-19 |
| Contactos auxiliares y cadena | emulados en Python en `GVL_FS.iEntradasFS` — D-19 |
| HMI administrativa | `py -m src.hmi_admin.hmi_admin --edad 3` (solo lectura, OPC UA) |
| HMI de operación | WebVisu en el celular, `http://<IP del PC>:8080/webvisu.htm` |
| Lanzador | `src/visualizacion/prueba_B28_tres_apps.bat` |

## Resultado (`results/B27_planta3d_20261206_132257`, `results/B28_log_prueba.txt`)
| Viaje | Llegada (s) | Error de nivelación (mm) | Contactor | Latencia orden → confirmación (ms) |
|---|---|---|---|---|
| 0 → 3 | 23,8 | −7,13 | K1 subir | 63,0 |
| 3 → 0 | 46,2 | +8,12 | K2 bajar | 62,4 |
| 0 → 5 | 75,4 | −6,67 | K1 subir | 61,8 |
| 5 → 2 | 97,7 | +8,15 | K2 bajar | 62,6 |

* 4/4 viajes con el ciclo completo de estados del PLC (REPOSO → MARCHA → LLEGADA → APERTURA → PUERTA_ABIERTA → CIERRE → REPOSO).
* Error de nivelación máximo 8,15 mm (tolerancia `GVL_Param.TOL_NIVEL` = 10 mm).
* Alarmas al final: 0. Violación de invariantes: no.
* Arranque: el PLC arranca en FALLO (dato de planta caducado, b2) y se reconoce automáticamente al llegar datos de la planta.
* La HMI administrativa registró 26 eventos durante la corrida (`results/B28_hmi_admin_20261206_132252/`).

## Corridas previas del mismo día
| Corrida | Resultado | Causa |
|---|---|---|
| 12:25–12:50 | FluidSIM pausa con "Sync Write: cannot convert" | Escritura OPC DA desde FluidSIM (D-19) |
| `B27_planta3d_20261206_131133` | Se detuvo en la primera llamada | El servidor OPC UA rechaza la escritura del arreglo `aSolicitud` completo; corregido con IndexRange |

## Procedimiento
1. Start PLC (bandeja) — la aplicación arranca sola (proyecto de arranque).
2. FluidSIM: abrir `B25_circuito_traccion_lectura.ct` y Play (aceptar los avisos de dibujo). Si se descargó el PLC después de abrir FluidSIM, cerrar y abrir FluidSIM.
3. Doble clic en `src\visualizacion\prueba_B28_tres_apps.bat` (prueba automática) o `planta3d_con_codesys.bat` (uso interactivo con panel).
4. Celular: `http://<IP del PC>:8080/webvisu.htm` (la IP la da `mostrar_direccion_hmi.bat`).
5. El runtime en modo demo se detiene a las ≈ 2 h: Stop/Start PLC.
