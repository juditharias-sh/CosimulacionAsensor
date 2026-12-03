# B21_20261203_180503 — Prueba Python ↔ CODESYS por OPC UA

- **Etiqueta:** salida de integración real entre programas (Python 3.14.7 + asyncua 2.1.0 ↔ CODESYS Control Win 3.5.15.40, aplicación `B21_conectividad` desde IDE SP9). Sin FluidSIM (en espera de licencia, D-09).
- **Descubrimiento:** nodos obtenidos de la instalación, p. ej. `ns=4;s=|var|CODESYS Control Win V3.Application.GVL_IO.bSalidasFS`. Calidad `Good` en las 6 variables.
- **Eco Python → PLC → Python** (`--sin-fluidsim`: confirmación = bit 0 de `bSalidasFS`): 6/6 confirmados; latencia 15,8–32,9 ms (resolución limitada por el ciclo del PLC y el muestreo de 10 ms del script).
- **No probado aún:** lazo por el relé K1 de FluidSIM; pérdida de enlace y reconexión (requiere detener el PLC manualmente durante la fase `--duracion-perdida`).
