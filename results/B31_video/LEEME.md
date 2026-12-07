# B31 — Video de la cosimulación completa (2026-12-06, 18:58–19:04)

**Archivo:** `B31_cosimulacion_20261206_185844_editado.mp4`
* 5 min 15 s, 1600×832 a 8 fps.
* Se grabó la pantalla del PC de la autora con `src/visualizacion/grabar_pantalla.py`, lanzado desde `grabar_pantalla_B31.bat`.

**Edición:**
* Se cubrió con un recuadro gris la zona derecha donde estaba la ventana del asistente (ajena a la prueba).
* Se recortó el final: los últimos 105 s eran solo de reposo.
* El original de 7 min, sin editar, queda solo en el PC de la autora.

**Aplicaciones en pantalla:**
* PLC CODESYS Control Win 3.5.9.10 con `B25_integracion` (aplicación de inicio).
* CODESYS IDE en línea (VIS_Operacion, VIS_Fallas, VIS_Admin).
* FluidSIM 4.2 con `B25_circuito_traccion_lectura.ct`.
* Planta 3D MuJoCo con su panel de pasillo.
* HMI administrativa en Python.

**Registro de estados:** `results/B28_hmi_admin_20261206_185909/eventos.csv`.

| Tiempo del video | Hora | Qué se ve |
|---|---|---|
| 0:00–0:29 | 18:58:44 | Arranque de la planta 3D y de la HMI administrativa; el PLC queda en FALLO «Dato de planta caducado» mientras la planta no responde |
| 0:45 | 18:59:29 | «Reconocer alarmas» → INICIALIZACIÓN → REPOSO |
| 0:53–1:05 | 18:59:37 | Llamada de cabina a P3: viaje en la planta 3D, K1 confirmado, curva de posición en la HMI |
| 1:16–1:25 | 19:00:00 | Llamada de pasillo ▼ P5 (botón naranja en el panel y en el hueco de la HMI) |
| 2:07 | 19:00:51 | En VIS_Operacion: ▲ P1 → botón iluminado, piloto ▼ BAJANDO |
| 2:41 | 19:01:25 | Obstáculo persistente en P1 → FALLO; VIS_Fallas muestra el piloto Falla y la lámpara «Obstáculo persistente» |
| 3:01–3:10 | 19:01:45 | Reconocer desde VIS_Fallas → REPOSO (piloto verde); pantalla VIS_Admin con contadores y usuario |
| 3:21 | 19:02:05 | Llamada a P4 → piloto ▲ SUBIENDO en VIS_Operacion |
| 3:43 | 19:02:27 | Viaje P4 → P0: HMI administrativa (K2 bajar) y FluidSIM con la bobina K2 energizada |
| 4:14 | 19:02:58 | Abrir / Cerrar puerta desde el panel en P0 |
| 4:32–4:52 | 19:03:16 | Viaje a P2 y vuelta a REPOSO |

Capturas fijas de los mismos momentos: `docs/evidencias/B31_*.jpg`, descritas en `docs/evidencias/LEEME_B31.md`.
