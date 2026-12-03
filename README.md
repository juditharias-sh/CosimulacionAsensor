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

_Ninguno todavía._
