# B24 · Núcleo predictivo (OE2) — corrida 2026-12-03 18:31

**Etiqueta de evidencia:** `datos/` = salida de cosimulación reducida (física reducida + sensores virtuales + degradación simulada); `metricas_*.csv` y `figuras/` = resultado de campaña. Todos los parámetros son supuestos de escenario (`docs/SUPUESTOS.md`). Diseño en `docs/DECISIONES.md` D-12 a D-14.

**Regenerar:** `python -m src.pronostico.ejecutar_B24` (semilla 20261203, 30 + 10 unidades, 30 años, paso 4 000 viajes). Tarda ≈ 5 min con 2 núcleos.

## Qué contiene
| Archivo | Contenido |
|---|---|
| `datos/flota.csv.gz` | 43 840 filas (unidad, paso): 8 observables externos + columnas `verdad_*` (solo evaluación) |
| `datos/eventos.csv` | 1 046 fallos (inicio y fin de cada vida, en viajes) |
| `metricas_alarmas.csv` | Detección de desviaciones por mecanismo en las 10 unidades de prueba |
| `metricas_rul.csv` | MAE, sesgo, RMSE, MAE por tramo de vida, últimos 180 días, cobertura del intervalo, aviso de pedido; calidad de estimación del daño |
| `figuras/` | MAE por mecanismo y modelo; RUL en una vida de prueba (T05, T02, P03); indicador frente a daño verdadero; índice de anomalía global |
| `manifiesto.json` | Argumentos, semillas, unidades de cada partición, hash de configuración, versiones, importancias |

## Lectura rápida (unidades de prueba)
* **El monitor sí ve el desgaste.** El daño estimado solo con señales externas explica el 70–96 % de la varianza del daño verdadero (R² 0,96 contactores, 0,96 correa, 0,94 aceite, 0,93 rodillos, 0,92 rodamientos; el más débil es el motor de puerta, 0,70).
* **El RUL tiene una incertidumbre propia del proceso.** Aunque el daño se estima bien, la vida restante varía mucho porque el desgaste futuro es aleatorio (proceso gamma con saltos). El mejor modelo (daño estimado + proceso gamma) reduce el MAE frente a la vida típica en 7 de 9 mecanismos, por ejemplo contactores de 403 a 293 días, aceite de 359 a 279 días y rodillos de 584 a 446 días.
* **La extrapolación de tendencia es la peor en general.** Las pendientes son ruidosas y casi nulas al inicio de la vida.
* **El intervalo conformal da una cobertura cercana al 80 % nominal** en la mayoría de los mecanismos (0,74–0,83). El contacto de enclavamiento (P04) queda en 0,60 y el devanado (T04, con solo 6 vidas de prueba) en 0,93.
* **Aviso de pedido (p10 del RUL ≤ plazo de repuesto + 30 días):**
  * Llega a tiempo en 87–98 % de las vidas de T02, T05, P02, P03 y P04.
  * En la mayoría de los casos es prematuro, a más de 270 días del fallo.
  * Para engranajes (T01) no se emite.

  El umbral del aviso es una variable de decisión que se ajusta por costo en la Etapa 4.
* **Las alarmas por indicador no aíslan el mecanismo.** La vibración es común a engranajes y rodamientos, y la corriente del operador es común al motor de puerta y a los rodillos. Por eso las anticipaciones de T01 y P01 están infladas por el desgaste del otro mecanismo. Se reportan como *desviación detectada*, no como diagnóstico.

## Limitaciones
* La vibración y la corriente son sintéticas (D-07). No hay firmas espectrales y la separación entre mecanismos es menor que con sensores reales.
* Pocas vidas de prueba en T01 (11), T04 (6) y P04 (15): sus métricas tienen mucha incertidumbre muestral.
* Las vidas censuradas al final de la simulación se excluyen de la evaluación del RUL.
