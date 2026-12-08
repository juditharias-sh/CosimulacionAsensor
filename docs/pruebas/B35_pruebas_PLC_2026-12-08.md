# Pruebas con el PLC en el equipo de la autora, 8 de diciembre de 2026

Entorno: CODESYS V3.5 SP9 Patch 1 con CODESYS Control Win V3, proyecto `codesys/B25_integracion.project` en ejecución y sin cambios respecto al programa descargado; FluidSIM 4.2 con `fluidsim/B25_circuito_traccion_lectura.ct` en modo simulación; Python 3.14. Ejecutadas por el asistente con control del equipo, a pedido de la autora.

## 1. Tres aplicaciones conectadas (B28)

| Corrida | Resultado |
|---|---|
| `prueba_B28_tres_apps.bat`, edad 3 años | No aprobada: 0 de 4 viajes. Con la semilla 7 los rodillos fallan por un choque antes de los 2 años del calentamiento sin mantenimiento (daño 1,32, fricción 69 N); la puerta no termina de abrir y el PLC dispara, correctamente, «puerta fuera de tiempo». Registro `results/B27_planta3d_20261208_130140` |
| `prueba_B28_tres_apps_edad1.bat`, edad 1 año | Aprobada: 4 de 4 viajes (3, 0, 5, 2), error de nivelación máximo 8,15 mm, latencia del contactor 60,8 a 64,5 ms, 0 alarmas, sin violación de invariante. Registro `results/B27_planta3d_20261208_130501` |

Hallazgo: la HMI administrativa muestra los rodillos con 54,8 % de vida consumida a los 3 años porque estima por conteo de exposición y no ve los choques que la planta sí simula. Queda como limitación declarada o como decisión de la autora sobre el calentamiento de la planta.

## 2. Campaña de fallas B34 con el PLC

Corrección previa: `campana_fallas_B34.py` escribía el arreglo completo `aSolicitud`, que el servidor OPC UA rechaza con BadEncodingError, como ya se había visto en B28; ahora escribe cada piso por IndexRange.

Corrida `results/B34_campana_fallas_20261208_130856`: 5 de 7 aprobados.

| Escenario | Resultado |
|---|---|
| E0 viaje normal | Aprobado, nivelación −6,18 mm |
| E1 solicitudes simultáneas | Aprobado, sin órdenes opuestas simultáneas |
| E2 confirmación invertida | No aprobado por criterio: detección y paro a 1 122 ms, alarma correcta, frenado y recuperación correctos |
| E3 ambas confirmaciones | No aprobado por criterio: 1 121 ms, misma situación que E2 |
| E4 caída del final de puerta cerrada | Aprobado, paro a 127 ms |
| E5 sobrerrecorrido R-12 | Aprobado, alarma a 125 ms |
| E6 congelación del PLC | Aprobado, pero no válido: la cabina ya había llegado cuando se pulsó Stop |

E2 y E3: el PLC tiene `GVL_Param.T_CONF_KM = T#1s`, así que no puede declarar la falla antes de 1 s; el criterio del script, menor o igual a 1 000 ms, es más estricto que el diseño del PLC. Pendiente de decisión de la autora.

Repetición de E6, `results/B34_campana_fallas_20261208_131337`: aprobada con la cabina en marcha a 1,0 m/s en x = 4,65 m; la planta detectó latido y eco detenidos, frenó en menos de 1 s, el PLC se reanudó tras 14,6 s y no hubo marcha sin nueva solicitud.

Observación: al terminar, la HMI administrativa mostraba el piloto «Violación de invariante» encendido, probablemente enclavado durante la inyección de E3.

## 3. Registro de sustituciones (B33)

Ingreso en la WebVisu con el usuario de prueba `prueba_claude`; la HMI administrativa mostró la sesión activa. Sustitución de «Contactores de marcha»: la vida consumida pasó de 29 % a 0 %, la próxima sustitución recomendada pasó del 2027-10-08 al 2028-06-25 y el evento quedó en `data/registro_sustituciones.json` con el usuario de la sesión y el supuesto de restauración perfecta. La HMI no escribe en el PLC.

Nota: el registro de prueba quedó en `data/registro_sustituciones.json`; la autora decide si se conserva o se borra.

## Decisiones de la autora (D-27)
1. Prueba de tres aplicaciones con edad 1 año.
2. Criterio de E2 y E3: T_CONF_KM + 250 ms = 1 250 ms; con ese criterio las mediciones de hoy cumplen, se repetirán con el script corregido.
3. Registro de prueba borrado; en adelante el usuario de prueba es «Judith».
