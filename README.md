# CosimulacionAsensor

Trabajo de grado — Diplomado en Automatización Industrial.
Supervisión no invasiva para mantenimiento predictivo de un ascensor residencial (conjuntos de tracción y puertas) mediante cosimulación Python – CODESYS – FluidSIM.

> Estado: **Etapa 2 en preparación.** Este repositorio todavía no contiene un simulador funcional.
> Solo se listan aquí comandos que ya fueron ejecutados y comprobados.

## Estructura

| Carpeta | Contenido |
|---|---|
| `docs/` | Arquitectura, decisiones, inventario, bitácora de uso de IA, matriz OE1 |
| `config/` | Parámetros y contrato de señales (ejemplos separados de configuraciones usadas) |
| `src/` | `planta/`, `sensores/`, `adaptadores/`, `pronostico/`, `politicas/`, `analisis/`, `hmi_admin/` |
| `codesys/` | Proyecto nativo CODESYS, exportaciones ST/PLCopenXML, capturas |
| `fluidsim/` | Circuitos nativos FluidSIM, imágenes e inventario de nodos OPC |
| `data/` | Catálogo de datasets; los originales grandes NO se versionan |
| `tests/` | Pruebas ligadas a riesgos, requisitos e interfaces |
| `results/` | Una carpeta por corrida, con manifiesto |
| `prompts/`, `plantillas/`, `guias/` | Encargos por etapa, formatos vacíos, guías de acompañamiento |

## Etapas

1. Diagnóstico y matriz trazable (OE1) — propuesta entregada, en revisión.
2. Arquitectura de cosimulación e inteligencia predictiva (OE2) — en preparación.
3. HMI técnica (CODESYS) y administrativa (Python) (OE3).
4. Campañas de evaluación comparativa de cuatro políticas (OE4).

## Comandos verificados

En el entorno de desarrollo (Python 3.13, numpy 2.5, pandas 3.0, scipy 1.18, matplotlib 3.11, pyyaml), 2026-12-03:

```bash
python -m pytest -q tests                 # 26 pruebas del modelo de planta (guía §3.5)
python -m src.analisis.verificar_planta   # corrida de verificación -> results/B22_verificacion_planta_*/
python -m src.analisis.generar_supuestos  # regenera docs/SUPUESTOS.md desde config/
```

En CODESYS V3.5 SP9 (equipo Windows de la autora): proyecto `codesys/B23_logica_plc.project` en modo Simulación, `PRG_Pruebas.xIniciar := TRUE` ejecuta la matriz §5.3 (ver `docs/pruebas/B23_matriz_pruebas_plc.md`).

Pendiente de verificar en el equipo Windows de la autora: `py -m pip install asyncua` y `py src/adaptadores/prueba_conectividad_opcua.py`.

### Bloque 2.4 — núcleo predictivo
```
python -m src.pronostico.ejecutar_B24            # ≈ 5 min, escribe results/B24_nucleo_predictivo_<marca>/
```

### B26 — simulación animada 3D (MuJoCo)
```
pip install mujoco imageio imageio-ffmpeg
python -m src.visualizacion.simulacion_3d --anios 10            # ventana interactiva
python -m src.visualizacion.simulacion_3d --anios 1 --video results/B26_simulacion_3d/prueba.mp4
```
En Windows: `src/visualizacion/instalar_y_probar_B26.bat`, `ver_simulacion_3d.bat`, `grabar_video_B26.bat`. Ver D-17.

### B27/B28 — cosimulación en tiempo real con CODESYS, FluidSIM y HMI dual
| Qué | Cómo (Windows, doble clic) |
|---|---|
| Planta 3D + panel de pasillo + HMI administrativa con el PLC real | `src/visualizacion/planta3d_con_codesys.bat` |
| Prueba automática de las tres aplicaciones (viajes 3,0,5,2) | `src/visualizacion/prueba_B28_tres_apps.bat` → `docs/pruebas/B28_tres_apps.md` |
| Planta 3D sin CODESYS (PLC emulado) | `src/visualizacion/planta3d_demo_sin_plc.bat` |
| HMI administrativa (PC, solo lectura) | `src/hmi_admin/hmi_admin.bat` · demostración sin PLC: `hmi_admin_demo.bat` |
| HMI del celular (WebVisu) | `http://<IP del PC>:8080/webvisu.htm` — IP con `src/visualizacion/mostrar_direccion_hmi.bat`. Pantallas: Operación (pisos, pasillo ▲▼, puertas, sentido), Administración, Fallas / Pilotos (D-23) |
| Prueba de botonera, pilotos y fallas | `docs/pruebas/B30_botonera_pilotos_fallas.md` (11/11) |
| FluidSIM 6 (circuito de mando con retorno al PLC) | `fluidsim/B25_circuito_traccion.ct` en marcha, con los módulos OPC In y Out |
| Prueba de las tres aplicaciones con FluidSIM 6 | `src/visualizacion/prueba_tres_apps_FluidSIM6.bat` → `results/FS6_log_tres_apps.txt`; videos en `results/FS6_video/` |

Orden de arranque: Start PLC → FluidSIM 6 con el circuito en marcha → lanzador. El runtime demo se detiene a las ≈ 2 h (Stop/Start PLC). Decisiones D-18 a D-21 y D-23.

### B31 — Video y capturas de la cosimulación completa
| Qué | Dónde |
|---|---|
| Video de 5 min (planta 3D, PLC, FluidSIM, HMI administrativa, VIS_Operacion / Fallas / Admin) | `results/B31_video/B31_cosimulacion_20261206_185844_editado.mp4` (línea de tiempo en `results/B31_video/LEEME.md`) |
| Capturas para figuras | `docs/evidencias/B31_*.jpg` (descritas en `docs/evidencias/LEEME_B31.md`) |
| Grabar de nuevo la pantalla (7 min) | `src/visualizacion/grabar_pantalla_B31.bat` |
| Estado general y arranque | `docs/ESTADO_SESION.md` |

### B32 — Indicadores de gestión (OE3) y matriz OE1
* `py -m src.hmi_admin.hmi_admin --edad 3` (o `--demo`): pestaña «Gestión del mantenimiento» con energía estimada, disponibilidad, vida remanente P10–P50–P90, aprovisionamiento e intervenciones (D-24). Solo lectura.
* `python -m src.analisis.generar_matriz_oe1` regenera `docs/matriz_OE1.xlsx` (matriz trazable, restricciones R-01 a R-12, observabilidad, fichas, ficha paramétrica, contrato de señales).

### OE4 — Monte Carlo pareado de políticas (B29)
```
python -m src.politicas.montecarlo --sensibilidad   # ≈ 45 s, results/B29_montecarlo_<marca>/
python -m pytest -q tests                           # 41 pruebas
```
Resultados y lectura: `results/B29_montecarlo_20261206_141727/LEEME.md` (D-22).
