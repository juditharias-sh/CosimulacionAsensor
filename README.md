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
