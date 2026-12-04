# B26 · Simulación animada 3D (MuJoCo) con indicadores

**Etiqueta de evidencia:** demostración visual con modelos de escenario (datos simulados). No es resultado de campaña.

* `B26_prueba_1anio.mp4`: 1 año simulado (36 ciclos animados, cada uno representa 4 000 viajes reales, unos 10 días), 80 s de video. Se ejecutó en el equipo de la autora (Python 3.14.7, MuJoCo 4.1.0) el 2026-12-04.
* `B26_prueba_1anio.json` / `_ciclos.csv`: resumen y valores por ciclo: daño real D y estimado D̂ por mecanismo, error de seguimiento MuJoCo vs modelo Python y tiempo de apertura medido en MuJoCo.
* Resultado de la prueba:
  * Error de seguimiento máximo: 3,5 mm.
  * Tiempo de apertura: MuJoCo da 0,24 s menos que el modelo reducido (2,19 vs 2,44 s), porque el control de posición de las hojas en MuJoCo no reproduce el perfil de velocidad del modelo.
  * 0 ciclos con motor de puerta saturado.
  * Disponibilidad del 100 % en el primer año.
* Reproducir: `src/visualizacion/instalar_y_probar_B26.bat`. Ventana interactiva: `ver_simulacion_3d.bat`. Video de 10 años: `grabar_video_B26.bat`.
* El video de prueba se generó antes de tres correcciones de presentación posteriores:
  * La media móvil de los indicadores pasó a ser causal, sin la caída en los bordes.
  * Se acortaron los títulos.
  * El tiempo de puerta muestra "—" mientras no se ha medido.
