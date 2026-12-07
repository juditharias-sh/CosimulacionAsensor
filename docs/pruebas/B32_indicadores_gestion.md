# B32 · Indicadores de gestión de la HMI administrativa (OE3) — prueba integrada

**Fecha:** 2026-12-07, 07:23–07:25 (equipo de la autora). **Montaje:** CODESYS SP9 (PLC B25 en Run) + planta 3D en Python (`planta3d_con_codesys.bat`) + HMI administrativa (`src/hmi_admin/hmi_admin.bat`, edad de la instalación 3 años). FluidSIM abierto, en lectura (D-19).
**Tipo de evidencia:** verificación funcional. Los valores de energía, vida remanente y referencias B29 son estimaciones del modelo con supuestos de escenario (D-24), no mediciones.

| # | Acción | Esperado | Observado | Resultado |
|---|---|---|---|---|
| 1 | Abrir la HMI con el PLC en FALLO (sin planta) | Disponibilidad de la sesión 0 % | 0,0 % mientras el PLC estuvo en FALLO | OK |
| 2 | Pestaña «Gestión del mantenimiento» | Cinco tarjetas: energía, disponibilidad, vida remanente P10–P90, aprovisionamiento, intervenciones | Las cinco visibles y actualizándose | OK |
| 3 | Tres viajes (P0→P4→P2→P5) desde el panel de la planta | Energía de la sesión crece con los viajes y el tiempo | 0,021 kWh al final (≈ 5,5 Wh/viaje + 150 W de auxiliares) | OK |
| 4 | Entrar y salir de modo mantenimiento | Registro con hora en «Intervenciones»; la disponibilidad baja | 07:24:21 entrada / 07:24:27 salida; disponibilidad 94,5 % | OK |
| 5 | Pronóstico con edad 3 años | P10 ≤ P50 ≤ P90; contactores (≈3,4 a de vida) piden repuesto hoy | Contactores 88 % consumido, «HOY»; rodillos «preparar» (2026-12-20) | OK |
| 6 | Referencia B29 | Disponibilidad por política a 10 años | Correctiva 95,42 % … Predictiva+inv. 99,49 % (igual a `resumen.csv`) | OK |
| 7 | Solo lectura | Ninguna escritura al PLC | La HMI solo usa `read_values`; resumen con `solo_lectura: true` | OK |

Registro: `results/B28_hmi_admin_20261207_072307/` (eventos.csv y resumen.json con disponibilidad, energía y pronóstico). Captura: `docs/evidencias/B32_hmi_gestion_mantenimiento.jpg`. Pruebas automáticas: 46/46 (`tests/test_indicadores.py` + anteriores), corridas en el entorno de desarrollo; en el equipo de la autora falta instalar `pytest` y `openpyxl` (`py -m pip install -r requirements.txt`).
