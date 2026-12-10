# Estado del trabajo — 2026-12-07 07:30 (día de la radicación)

## Dónde está cada cosa
* **PC de la autora:** `Documentos\TESIS\`, copia completa y sincronizada con el repositorio. Las únicas exclusiones son las intencionales:
  * `data\originales\Lenze-GD.zip.part` (archivo grande);
  * `results\ipconfig.txt` y `results\direccion_hmi_celular.txt` (datos de red);
  * el video B31 sin editar (muestra una ventana ajena a la prueba).
* **GitHub:** `juditharias-sh/CosimulacionAsensor`.
  * Rama de trabajo: `desarrollo`.
  * Rama principal: `main`, que se actualiza desde `desarrollo` mediante una solicitud de integración (*pull request*).
* **Proyecto del PLC:** `codesys\B25_integracion.project`. Está cargado en el runtime con aplicación de inicio, así que arranca solo al dar Start al PLC.

## Objetivos (redacción del documento de grado; no se modifica)
| Objetivo | Estado | Evidencia principal |
|---|---|---|
| OE1 Matriz trazable de variables, modos de falla, restricciones de seguridad y fuentes | Cerrado (fichas E-01/E-02 por completar) | `docs/matriz_OE1.xlsx` (B32), D-24 |
| OE2 Cosimulación Python–CODESYS–FluidSIM con operación, sensado externo, degradación y estimación de condición y RUL | Cerrado (FluidSIM 6 devuelve contactos y cadena al PLC, prueba FS6; datos sintéticos) | `docs/pruebas/B28_tres_apps.md`, `results/B22_*`, `results/B24_*` |
| OE3 HMI técnica y administrativa con energía, disponibilidad, salud, incertidumbre, aprovisionamiento e intervenciones | Cerrado | `docs/pruebas/B30_botonera_pilotos_fallas.md` (11/11), `docs/pruebas/B32_indicadores_gestion.md` (7/7), D-24 |
| OE4 Pruebas funcionales y Monte Carlo pareado de cuatro políticas (+ contraste) a 5 y 10 años | Cerrado | `docs/pruebas/B23_*`, `results/B29_montecarlo_*`, D-22 |

## Evidencia audiovisual
* **Video de la cosimulación completa (B31, 7 min):** `results/B31_video/B31_cosimulacion_20261206_185844_editado.mp4`. Muestra:
  * la planta 3D;
  * el panel de pasillo;
  * la HMI administrativa;
  * VIS_Operacion, VIS_Fallas y VIS_Admin en línea;
  * FluidSIM con K1/K2; los videos con FluidSIM 6 están en `results/FS6_video/`.
* **Capturas para figuras:** `docs/evidencias/B31_*.jpg` (ver `docs/evidencias/LEEME_B31.md`).
* **Renders de presentación:** `results/B26_presentacion/`.

## Arranque para una demostración
1. Start PLC (ícono de CODESYS Control Win V3 en la bandeja). El runtime demo se detiene a las ≈ 2 h.
2. FluidSIM 6: `fluidsim\B25_circuito_traccion.ct` en marcha, con los módulos OPC In y Out.
3. Doble clic en `src\visualizacion\planta3d_con_codesys.bat`. Luego «Reconocer alarmas» en el panel.
4. Celular en la misma red wifi: `http://<IP>:8080/webvisu.htm` (IP con `mostrar_direccion_hmi.bat`).
5. Opcional: `src\visualizacion\grabar_pantalla_B31.bat` graba 7 min de pantalla en `results\B31_video\`.

## Pendientes
* Prueba final desde el celular de la autora con las pantallas nuevas.
* Completar las fichas E-01 y E-02 (pestaña «Fichas de evidencia» de `docs/matriz_OE1.xlsx`).
* R-12: probar el disparo del sobrerrecorrido (hoy solo se revisó la señalización).
* Redacción del documento de tesis con base en `docs/DECISIONES.md`, `docs/pruebas/` y los LEEME de resultados.
* Licencias: falta captura del gestor de licencias de CODESYS SP9 y de FluidSIM 6 (ver `INVENTARIO.md`).
