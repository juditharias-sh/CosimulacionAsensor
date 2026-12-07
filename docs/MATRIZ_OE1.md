# Matriz trazable OE1

La matriz de trabajo se mantiene en una hoja de cálculo con cinco pestañas:

1. **Matriz OE1** — ID, conjunto, componente, modo de falla, mecanismo, decisión de mantenimiento, variable física, señal externa, sensor no invasivo, uso de la señal, restricción vinculada, reloj de exposición, propietario del estado, fuente, calidad del dato, nivel de evidencia, estado.
2. **Restricciones seguridad** — requisito → decisión → prueba → evidencia (R-01 a R-12).
3. **Observabilidad** — característica, disponibilidad en dataset, observabilidad externa, decisión de inclusión.
4. **Fichas de evidencia** — campos de la guía §2.2.
5. **Ficha paramétrica** — parámetros del caso con origen (manual / calculado / supuesto / pendiente).

Componentes con pronóstico: tracción T-01 a T-06 (reductor, aceite, rodamientos, devanado, contactores, viaje); puertas P-01 a P-04 (motor del operador, correa, rodillos, contacto de enclavamiento); transversales X-01 a X-03 (calidad del dato, utilización, energía).

La matriz está en `docs/matriz_OE1.xlsx` (B32, D-24). Se genera desde los archivos versionados con `python -m src.analisis.generar_matriz_oe1`; incluye además una pestaña con el contrato de señales. Las fichas E-01 y E-02 quedan pendientes de completar por la autora.
