# Bitácora de asistencia de IA (guía §12.3)

Registro de cada tarea en la que intervino Claude (Anthropic): tarea, archivos afectados, revisión humana y verificación.

| Fecha | Tarea | Archivos / artefactos | Revisión de la autora | Verificación |
|---|---|---|---|---|
| 2026-12-03 | Etapa 1: lectura de la guía técnica, diagnóstico de requerimientos y propuesta de estructura de la matriz OE1 | Hoja de cálculo "Matriz trazable OE1" (5 pestañas) | Revisada en ventana de supervisión 1; decisiones D-02, D-03, D-06 | Contenido marcado "Propuesto"; fuentes pendientes de verificación por la autora |
| 2026-12-03 | Inventario de software por control del equipo (solo lectura) | `docs/INVENTARIO.md` | Pendiente | Ventanas "Acerca de" de FluidSIM y página de inicio de CODESYS |
| 2026-12-03 | Estructura inicial del repositorio y registro de decisiones | `README.md`, `docs/*` | Pendiente | — |
| 2026-12-03 | Bloque 2.1: proyecto CODESYS B21 (GVL_IO, PLC_PRG, Symbol configuration) por control del equipo; script Python OPC UA | `codesys/`, `src/adaptadores/prueba_conectividad_opcua.py` | Supervisada en sesión | Compilación 0 errores; aplicación en ejecución en runtime 3.5.15.40; script pendiente de ejecución por la autora |
| 2026-12-03 | Bloque 2.2: parámetros de escenario, contrato de señales, modelo de planta (tracción, puertas), degradación, sensores virtuales y pruebas | `config/*.yaml`, `src/planta/`, `src/sensores/`, `tests/test_planta.py`, `src/analisis/verificar_planta.py` | Pendiente (ventana de supervisión 2) | 26 pruebas pasan; corrida `results/B22_verificacion_planta_*` |
| 2026-12-03 | Bloque 2.3: lógica PLC (DUT, 4 GVL, 5 FB, PLC_PRG, PRG_Pruebas) por control del equipo con autorización; matriz de pruebas §5.3 en simulación | `codesys/B23_logica_plc.project`, `codesys/fuentes_st/`, `docs/pruebas/B23_matriz_pruebas_plc.md` | Pendiente (ventana de supervisión 3) | Compilación 0 errores/0 advertencias; corrida 2: 8/8 pruebas OK e invariantes OK; corrida 1 con falla de guion en T4 documentada |
| 2026-12-03 | Registro de supuestos generado desde la configuración | `docs/SUPUESTOS.md`, `src/analisis/generar_supuestos.py` | Pendiente | Generación automática |
| 2026-12-03 | Bloque 2.1 (Python): instalación de asyncua y prueba OPC UA ejecutada por control del equipo (doble clic en `ejecutar_prueba_B21.bat`) | `src/adaptadores/`, `results/B21_20261203_180503/` | Solicitada por la autora | 6/6 ecos OK, latencia 15,8–32,9 ms |
| 2026-12-03 | Bloque 2.4: choques en puertas (D-12), recalibración de vidas (D-13), simulador de vidas, monitor de condición, anomalías y 4 modelos de RUL (D-14); descarga reanudable de Lenze-GD | `config/`, `src/pronostico/`, `tests/test_pronostico.py`, `results/B24_nucleo_predictivo_20261203_183122/`, `src/datos/descargar_lenze.py` | Pendiente (ventana de supervisión 4) | 29 pruebas pasan; 2 corridas preliminares reemplazadas (documentado en manifiesto) |
