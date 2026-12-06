# B29 · OE4 — Monte Carlo pareado de políticas de mantenimiento (2026-12-06)

**Etiqueta de evidencia:** resultado de campaña Monte Carlo sobre datos simulados. Todos los costos, plazos y vidas son **supuestos de escenario** (`config/politicas.yaml`, `config/degradacion.yaml`, `config/parametros_caso.yaml`). Diseño en `docs/DECISIONES.md` D-22.

**Regenerar:** `py -m src.politicas.montecarlo --sensibilidad` (semilla 20261206; 400 réplicas; ≈ 45 s).

## Diseño
* 9 mecanismos con desgaste gamma diario (tracción y puertas), 400 réplicas, calentamiento de 5 años (instalación en servicio), horizontes de 5 y 10 años.
* **Pareado:** las cinco políticas ven exactamente las mismas trayectorias de desgaste y el mismo ruido de medición (números aleatorios comunes), así las diferencias se deben a la política y no al azar.
* Políticas: correctiva; preventiva por tablas (sustitución al 70 % de la vida media); basada en condición (pedido con D̂ ≥ 0,60, sustitución con D̂ ≥ 0,85); predictiva + inventario (RUL p10 ≤ plazo + 30 d → pedido, ≤ 30 d → sustitución, repuesto mínimo para mecanismos de vida < 6 años); contraste: la misma regla predictiva con un predictor que solo conoce la edad (sin sensores).
* D̂ = daño verdadero + error de estimación con la magnitud medida en B24 (MAE 0,04–0,14 según mecanismo), con ruido autocorrelacionado.

## Resultados a 10 años (media de 400 réplicas)
| Política | Costo (u.m.) | Disponibilidad | Fallas | Días de parada |
|---|---|---|---|---|
| Correctiva | 27 173 | 95,4 % | 10,4 | 167 |
| Preventiva (tablas) | 21 186 | 97,8 % | 3,4 | 79 |
| Basada en condición | 26 725 | 99,3 % | 1,3 | 27 |
| **Predictiva + inventario** | 24 415 | **99,5 %** | **0,8** | **18** |
| Contraste: edad sin sensores | **17 185** | 98,0 % | 4,0 | 72 |

Diferencias pareadas frente a la correctiva (IC 95 %): la predictiva reduce las fallas en 9,6 (−92 %), la parada en 149 días (−89 %) y el costo en 2 759 u.m. (IC −3 365 a −2 152; −10 %). Ver `pareado.csv`.

## Lectura
1. **La predictiva es la que más disponibilidad da** (99,5 %) y la que menos fallas tiene. Casi elimina las compras urgentes: 0,04 frente a 10,4 en la correctiva.
2. **En costo, con los supuestos base, la mejor es la regla por edad sin sensores.** La predictiva paga el monitoreo (4 000 u.m. en 10 años) y el inventario. Este se encarece porque el error de estimación del daño en los mecanismos caros (engranajes y devanado, MAE ≈ 0,10) adelanta los pedidos.
3. **La sensibilidad decide** (`figuras/sensibilidad_10a.png`):
   * con parada costosa (300 u.m./día), la predictiva es la más barata;
   * con un plazo de repuesto corto (30 d), la predictiva baja casi al nivel de la preventiva;
   * sin costo de monitoreo, la predictiva queda en 20 757 u.m., cerca de la preventiva (21 459).

   El valor del pronóstico depende del costo de la indisponibilidad y del plazo de los repuestos, más que de la exactitud del modelo.
4. **El contraste muestra qué aporta medir.** Pasar de la regla por edad a la regla con sensores (predictiva) cuesta unas 7 200 u.m. más en 10 años y a cambio:
   * baja las fallas de 4,0 a 0,8;
   * baja la parada de 72 a 18 días.

## Archivos
`resumen.csv` (por política y horizonte), `pareado.csv` (diferencias frente a la correctiva con IC 95 % y probabilidad de ser mejor), `por_mecanismo.csv`, `por_replica.csv.gz`, `sensibilidad.csv`, `figuras/`, `manifiesto.json`.

## Limitaciones
* Costos, plazos y vidas son supuestos. Las conclusiones de costo son condicionales a ellos, por eso se reporta la sensibilidad.
* La indisponibilidad suma las paradas de cada mecanismo, sin solapes.
* El error de D̂ se modela como ruido con la magnitud de B24. No se reentrena el modelo dentro de cada réplica.
* Las reparaciones son perfectas: el daño vuelve a 0.

## Reproducibilidad
Repetida en el equipo de la autora (Windows 11, Python 3.14, numpy 2.5.5) con `src\politicas\ejecutar_montecarlo.bat`: `results/B29_montecarlo_20261206_143632/` (116 s). Diferencia máxima con esta corrida en `resumen.csv` y `sensibilidad.csv`: **0** (misma semilla, resultados idénticos).
