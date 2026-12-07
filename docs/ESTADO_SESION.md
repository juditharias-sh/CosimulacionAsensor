# Estado del trabajo — 2026-12-06 19:10 (víspera de la radicación)

## Dónde está cada cosa
* **PC de la autora:** `Documentos\TESIS\`, copia completa y sincronizada con el repositorio. Las únicas exclusiones son las intencionales:
  * `data\originales\Lenze-GD.zip.part` (archivo grande);
  * `results\ipconfig.txt` y `results\direccion_hmi_celular.txt` (datos de red);
  * el video B31 sin editar (muestra una ventana ajena a la prueba).
* **GitHub:** `juditharias-sh/CosimulacionAsensor`.
  * Rama de trabajo: `desarrollo`.
  * Rama principal: `main`, que se actualiza desde `desarrollo` mediante una solicitud de integración (*pull request*).
* **Proyecto del PLC:** `codesys\B25_integracion.project`. Está cargado en el runtime con aplicación de inicio, así que arranca solo al dar Start al PLC.

## Objetivos
| Objetivo | Estado | Evidencia principal |
|---|---|---|
| OE1 Modelo de planta y degradación | Cerrado | `results/B22_*`, `results/B24_*`, D-08, D-13 |
| OE2 Cosimulación Python–PLC–FluidSIM | Cerrado (FluidSIM solo lectura, D-19) | `docs/pruebas/B28_tres_apps.md` |
| OE3 HMI dual (celular WebVisu + administrativa Python + VIS_Admin) | Cerrado | `docs/pruebas/B30_botonera_pilotos_fallas.md` (11/11), D-20, D-21, D-23 |
| OE4 Monte Carlo pareado de cinco políticas | Cerrado | `results/B29_montecarlo_20261206_141727/LEEME.md`, D-22 |

## Evidencia audiovisual
* **Video de la cosimulación completa (B31, 7 min):** `results/B31_video/B31_cosimulacion_20261206_185844_editado.mp4`. Muestra:
  * la planta 3D;
  * el panel de pasillo;
  * la HMI administrativa;
  * VIS_Operacion, VIS_Fallas y VIS_Admin en línea;
  * FluidSIM con K1/K2.
* **Capturas para figuras:** `docs/evidencias/B31_*.jpg` (ver `docs/evidencias/LEEME_B31.md`).
* **Renders de presentación:** `results/B26_presentacion/`.

## Arranque para una demostración
1. Start PLC (ícono de CODESYS Control Win V3 en la bandeja). El runtime demo se detiene a las ≈ 2 h.
2. FluidSIM: `fluidsim\B25_circuito_traccion_lectura.ct`, Play.
3. Doble clic en `src\visualizacion\planta3d_con_codesys.bat`. Luego «Reconocer alarmas» en el panel.
4. Celular en la misma red wifi: `http://<IP>:8080/webvisu.htm` (IP con `mostrar_direccion_hmi.bat`).
5. Opcional: `src\visualizacion\grabar_pantalla_B31.bat` graba 7 min de pantalla en `results\B31_video\`.

## Pendientes
* Prueba final desde el celular de la autora con las pantallas nuevas.
* Redacción del documento de tesis con base en `docs/DECISIONES.md`, `docs/pruebas/` y los LEEME de resultados.
* Licencias: falta captura del gestor de licencias de CODESYS SP9 y de FluidSIM (ver `INVENTARIO.md`).
