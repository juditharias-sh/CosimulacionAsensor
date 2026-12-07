# B30 — Prueba de botonera, pilotos y página de fallas (WebVisu + planta 3D)

**Fecha:** 2026-12-06, 18:18–18:26 (hora del PC de la autora)
**Equipo:** PC de la autora, CODESYS V3.5 SP9 Patch 1 + Control Win 3.5.9.10, planta 3D (`planta3d_con_codesys.bat`, contactos emulados D-19), HMI administrativa en Python, WebVisu en `http://localhost:8080/webvisu.htm`.
**Proyecto:** `codesys/B25_integracion.project` (descarga completa + aplicación de inicio, 0 errores, 0 advertencias).
**Registros:** `results/B27_planta3d_20261206_182201/`, `results/B28_hmi_admin_20261206_182201/` (y la corrida previa `..._181128` / `..._181124`).

## Cambios probados (D-23)
* **VIS_Operacion:** botones de pasillo ▲/▼ junto a cada piso (P5 solo ▼, P0 solo ▲), que se iluminan mientras la llamada está pendiente; indicadores ▲ SUBIENDO / ▼ BAJANDO; botones ◀▶ ABRIR PUERTA y ▶◀ CERRAR PUERTA; botón Fallas / Pilotos.
* **VIS_Admin:** botón FALLAS Y PILOTOS.
* **VIS_Fallas:** pilotos de estado (Reposo, Viaje, Puertas, Falla, Mant) y 8 lámparas rojas de falla con rótulo; navegación Operación / Reconocer / Salir.
* Gestor de visualización: **«Emplear cadenas Unicode»** activado. Sin él, los símbolos ▲▼◀▶ aparecían como «?».

## Casos

| # | Acción (desde la WebVisu) | Esperado | Observado | Resultado |
|---|---|---|---|---|
| 1 | ▲ Piso 2 con la planta detenida | Botón ▲ y «Piso 2» iluminados (llamada pendiente) | Iluminados; la HMI Python muestra ▲ en P2 | OK |
| 2 | Ingreso (usuario de prueba) → VIS_Operacion | Navegación a la pantalla de operación | OK | OK |
| 3 | ▼ Piso 4 con la cabina en P0 | Viaje, piloto ▲ SUBIENDO encendido, llamada apagada al llegar | MARCHA 18:23:25, SUBIENDO en cian, llegada a P4 con la llamada apagada | OK |
| 4 | ABRIR PUERTA en REPOSO | Apertura en el piso actual | 18:24:01 APERTURA → 18:24:04 PUERTA_ABIERTA | OK |
| 5 | CERRAR PUERTA con la puerta abierta | Termina la espera de 4 s | Puerta abierta 1,7 s (18:24:04 → 18:24:05 CIERRE) | OK |
| 6 | ▲ Piso 0 con la cabina en P4 | Piloto ▼ BAJANDO encendido | BAJANDO en cian durante el descenso | OK |
| 7 | Fallas / Pilotos (desde Operación y desde Administración) | Abre VIS_Fallas; piloto Viaje en marcha | OK por ambos caminos; Viaje encendido | OK |
| 8 | Obstáculo persistente (panel de la planta) | Piloto Falla + lámpara «Obstáculo persistente» | 18:25:41 FALLO, alarma 0x20; Falla en rojo y lámpara roja | OK |
| 9 | Reconocer en VIS_Fallas (obstáculo retirado) | Vuelve a REPOSO, lámparas apagadas, piloto Reposo | 18:25:50 reconocidas, 18:25:54 REPOSO, Reposo en verde | OK |
| 10 | Operación en VIS_Fallas | Regresa a VIS_Operacion | OK | OK |
| 11 | Sin planta (al inicio) | Lámpara «Dato de planta caducado» + piloto Falla | Visto en el IDE en línea | OK |

**Resultado: 11/11 casos aprobados.** La cadena de seguridad abierta antes de un viaje deja el PLC en PREPARACION_VIAJE sin arrancar. Ese es el enclavamiento previsto, no una falla.

## Observaciones
* Al activar Unicode, el cambio en línea no permitió crear la aplicación de inicio («memoria insuficiente»). Se hizo Limpiar todo + descarga completa + Start + Crear aplicación de inicio.
* Tras la descarga completa la sesión de la WebVisu se reinicia: hay que volver a ingresar. La planta 3D también se reinicia (la HMI Python se reconecta sola).
