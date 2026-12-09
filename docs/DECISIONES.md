# Registro de decisiones

Cada decisión: fecha, contexto, decisión, alternativas consideradas y consecuencia. Una decisión cambiada se marca como reemplazada, no se borra.

## D-01 · 2026-12-03 · Alcance: cosimulación en lugar de maqueta física
El objetivo anterior de maqueta física se reemplaza por el alcance de cosimulación Python – CODESYS – FluidSIM acordado con el asesor (guía §2.3).

## D-02 · 2026-12-03 · Cuatro políticas de mantenimiento en OE4
Se comparan correctiva, preventiva por tablas, basada en condición y predictiva con inventario (guía §8.1), más un predictor sin información útil como contraste (guía §9.8). Motivo: separar el aporte del pronóstico del aporte de medir y de mantener inventario.

## D-03 · 2026-12-03 · Propietario de cada estado
- Python: modelo físico (mecánica, motor de inducción de tracción como aproximación par–eficiencia) y degradación.
- CODESYS: PLC — secuencia, permisos, enclavamientos, alarmas, HMI técnica.
- FluidSIM: circuito eléctrico de mando — contactores de marcha, cadena de seguridad, contacto de puerta, motor DC del operador de puertas.

## D-04 · 2026-12-03 · Versiones de software
CODESYS V3.5 SP9 Patch 1 y FluidSIM Pneumatics 4.2, ambos con licencia declarada por la autora.

## D-05 · 2026-12-03 · Arquitectura de comunicación (difiere de la preferida en la guía §4.1)
FluidSIM 4.2 solo ofrece cliente OPC DA (o DDE), no OPC UA. Por tanto CODESYS actúa como nodo central:

```
FluidSIM 4.2 ⇄ (OPC DA, servidor CODESYS) ⇄ CODESYS SP9 ⇄ (OPC UA o OPC DA, por verificar) ⇄ Python
```
Consecuencia: Python no lee FluidSIM directamente; los estados del circuito llegan a Python a través de variables de CODESYS. Protocolo Python–CODESYS se fija tras la prueba de conectividad (Bloque 2.1).

## D-06 · 2026-12-03 · Pronóstico también para contactores y contacto de puerta
Se incluye pronóstico de desgaste de contactores (T-05) y contacto de enclavamiento de puerta (P-04), estimado solo con señales externas (pinza de corriente en la alimentación, conteo óptico de ciclos, paradas observables). El monitor no se conecta ni escribe en la cadena de seguridad (restricciones R-04, R-11).

## D-07 · 2026-12-03 · Fidelidad del modelo de planta (guía §3.1)
Tracción: aproximación de par y eficiencia (no modelo electromagnético de inducción). Puertas: cinemática prescrita con jerk limitado y dinámica inversa de un motor DC con reducción. Reproduce fuerzas, pares, velocidades, potencia y energía por viaje según carga, sentido y degradación. No reproduce armónicos de corriente ni firmas espectrales: la vibración y la corriente externas se sintetizan en `src/sensores/virtuales.py` con amplitudes que dependen del daño. Desbalance de cables despreciado. Accionamiento no regenerativo (energía de frenado disipada en resistencia).

## D-08 · 2026-12-03 · Generador de degradación
Proceso gamma por mecanismo sobre su reloj de exposición (horas de motor, maniobras de contactor, ciclos de puerta), con flujos aleatorios separados por mecanismo e instancia. Vidas medias y efectos son supuestos de escenario (`config/degradacion.yaml`) hasta vincularlos a fichas de evidencia. El generador es independiente de las políticas (guía §8.3).

## D-09 · 2026-12-03 · FluidSIM en espera
La integración con FluidSIM queda en espera hasta disponer de una licencia válida (solicitud de prueba de FluidSIM 365 bloqueada por un error del formulario de Festo Colombia: falta el campo de código postal; caso reportado a Festo por la autora). El servidor OPC DA de CODESYS no está licenciado y no se usará. Las señales del circuito quedan definidas en `config/contrato_senales.yaml`.

## D-10 · 2026-12-03 · Estructura del PLC y pruebas de lógica
Organización según guía §5.1: `E_Estado` (10 estados), GVL de parámetros, de planta (entradas), de órdenes (salidas) y de HMI; FB de adquisición (caducidad por lote), puertas (permisos, supervisión de tiempo, conflicto de finales), tracción (permiso, exclusión de sentidos, supervisión de contactores) y alarmas (enclavamiento; reconocer no borra causas presentes). Coordinador en `PLC_PRG` con enclavamientos calculados fuera de la máquina de estados y un monitor de invariantes. Para probar la lógica sin depender de la integración se usa `FB_PlantaEmulada` (activada por `GVL_HMI.xModoPrueba`) y la secuencia automática `PRG_Pruebas`; sus resultados se rotulan "prueba de lógica" y no sustituyen las pruebas integradas. Lenguaje: ST (la representación LD/FBD de enclavamientos para el documento queda pendiente).

## D-11 · 2026-12-03 · Versiones combinadas de CODESYS
El entorno de programación es SP9 Patch 1 y el runtime instalado como servicio es Control Win 3.5.15.40 (de la instalación SP15). La descarga y ejecución del proyecto B21 funcionó con esta combinación; se registra como condición del entorno.

## D-12 · 2026-12-03 · Puertas: degradación simulada con choques (sin dataset de puertas)
El conjunto de datos del reto PHM Europe 2026 (puertas) no es descargable (enlace S3 responde 403) y no hay plazo para solicitarlo por correo. Por decisión de la autora (opción 2) las puertas se representan solo con degradación simulada. A la correa (P02) y los rodillos (P03) se les superpone un proceso de Poisson compuesto de choques (tasa 2·10⁻⁶ por ciclo, magnitud uniforme 2–14 % del daño de fallo) sobre el proceso gamma. Solo se toma la *forma* descrita en el reto (saltos de 2–14 %); no se usa ningún dato de él. Todos los valores son supuestos de escenario.

## D-13 · 2026-12-03 · Recalibración de vidas en horas de motor al ciclo residencial
Con 400 viajes/día (supuesto, `uso.viajes_dia`) el motor trabaja ≈ 0,7 h/día. Las vidas en horas de la versión 0.1 (5 000–25 000 h, típicas de servicio continuo) daban vidas calendario de 20–100 años, sin fallos de tracción en los horizontes de 5 y 10 años del OE4. Se recalibran (versión 0.2 de `config/degradacion.yaml`) para vidas calendario típicas del escenario: aceite 1 500 h (≈ 5 a), rodamientos 3 500 h (≈ 9–12 a), engranajes 6 000 h (≈ 17–20 a), devanado 8 000 h (≈ 28 a). Contactores y puertas no cambian. Son supuestos; se someten a sensibilidad en la Etapa 4.

## D-14 · 2026-12-03 · Diseño del núcleo predictivo (Bloque 2.4)
* Simulación reducida de vidas: 40 unidades × 30 años, paso de 4 000 viajes (≈ 10 días); en cada paso se observan 3 viajes aleatorios y una apertura de puerta con la física reducida y los sensores externos virtuales. Sustitución al llegar a D ≥ 1 (instancia nueva).
* Entradas de los modelos: 8 observables externos suavizados con mediana móvil causal (9 pasos), sus pendientes (18 pasos) y la edad de la instancia (registro de mantenimiento). Las columnas `verdad_*` solo se usan para evaluar.
* Referencia "sano": primer año de las unidades de entrenamiento. Anomalía global: distancia de Mahalanobis (umbral percentil 99,5). Alarma por mecanismo: indicador principal > 4 desviaciones de referencia durante 2 pasos.
* RUL: (1) vida típica sin señales, (2) extrapolación de tendencia del indicador hasta su nivel típico de fallo, (3) bosque aleatorio de RUL directo con intervalo 10–90 % calibrado por predicción conformal (ajuste en 24 unidades, calibración en 6), (4) híbrido estado + proceso: un bosque estima el daño D y el RUL es (1 − D̂) × vida media. Los bosques solo reciben señales del conjunto del mecanismo (tracción o puertas) para no aprender correlaciones espurias entre conjuntos.
* Partición por unidades: 30 de entrenamiento, 10 de prueba. Vidas censuradas al final de la simulación se excluyen del entrenamiento y la evaluación de RUL (se reportan).
* Aviso de pedido: primera vez que el p10 del RUL cae bajo plazo de repuesto + 30 días; se mide si llega a tiempo (RUL real ≥ plazo) y si es prematuro (> 3 × plazo).

## D-15 · 2026-12-03 · FluidSIM ⇄ CODESYS por OPC DA habilitado con la instalación SP9
La autora desinstaló CODESYS SP15 (runtime 3.5.15.40 y su OPC Server, que exigía licencia CodeMeter) y reinstaló SP9 Patch 1. Con el runtime 3.5.9.10 y el OPC Server de SP9 el lazo FluidSIM ⇄ CODESYS funciona (prueba B21b, `docs/pruebas/B21b_lazo_opcda_fluidsim.md`). Se reactiva la arquitectura de D-05: FluidSIM 4.2 ⇄ OPC DA ⇄ CODESYS SP9 ⇄ OPC UA ⇄ Python. Esto deja sin efecto la parte de D-09 sobre el OPC DA; FluidSIM 365 deja de ser necesario para la integración. Pendientes: repetir la prueba OPC UA con Python sobre el runtime 3.5.9.10 y confirmar con la universidad las condiciones de licencia del runtime y del OPC Server de SP9. D-11 queda reemplazada: IDE y runtime son ahora ambos SP9.

## D-16 · 2026-12-04 · Lazo de las tres aplicaciones aprobado y reglas de operación
Prueba B21c aprobada (10/10, 110–326 ms): Python (OPC UA) ⇄ CODESYS SP9 (runtime 3.5.9.10) ⇄ FluidSIM 4.2 (OPC DA). Decisiones derivadas:
* `GVL_IO.bEntradasFS` pasa de BYTE a **INT**: con BYTE, FluidSIM producía "Sync Write: cannot convert data type" al reabrir el circuito. Las variables que FluidSIM escriba se declararán INT.
* Los ítems OPC de los módulos de FluidSIM se configuran siempre con **Browse**, nunca escribiéndolos a mano.
* Orden de arranque fijo: PLC descargado y en Run → FluidSIM abierto → simulación en marcha ≈10 s → Python. Tras cada descarga del PLC se reinicia FluidSIM (el servidor OPC DA invalida los ítems al reconectar).
* FluidSIM: *OPC mode* sin *event buffer*, con *Save Settings on Exit* activado.
* La latencia medida (≤ 0,33 s) es compatible con el reloj rápido de supervisión pero no con lazos de control rápidos a través de FluidSIM: los enclavamientos de seguridad se mantienen dentro del PLC (D-10) y FluidSIM representa el circuito, no cierra lazos críticos.

## D-17 · 2026-12-04 · Simulación animada 3D con MuJoCo (B26)
* **Motor.** Se elige MuJoCo (4.1.0, licencia Apache 2.0, sin costo) sobre PyBullet por tres razones: tiene ruedas binarias para Windows y Python 3.14, sus restricciones de igualdad son exactas (contrapeso y polea acoplados a la cabina), modela la fricción seca por articulación (`frictionloss`) y renderiza fuera de pantalla sin ventana.
* **Modelo MJCF generado desde `config/`.**
  * Cabina, contrapeso y polea, con la inercia del motor reflejada.
  * Dos hojas de puerta.
  * Fricción de guías y de rodillos tomada del estado de degradación.
  * Límite de fuerza de la puerta derivado de kt degradado (se satura si el motor se debilita).
* **MuJoCo no reemplaza al modelo de planta del OE2.** Sigue la referencia del modelo Python con control de posición y prealimentación, y sirve para dos cosas:
  1. Visualizar.
  2. Verificar de forma cruzada la dinámica: se reportan el error de seguimiento y la diferencia del tiempo de apertura.
* **Escala temporal.** Cada ciclo animado representa 4 000 viajes reales. La degradación avanza con `EstadoDegradacion` (D-12, D-13).
* **D̂.** Se obtiene con un estimador cuadrático ajustado sobre la flota de B24, usando los observables suavizados más la edad. R² en las unidades de prueba: 0,70–0,90.
* **RUL.** Se calcula como (1 − D̂) × vida (media y p10).
* **Política mostrada: predictiva con inventario.**
  * Pedido cuando el RUL p10 es ≤ plazo + 30 d.
  * Stock mínimo de 1 para mecanismos de vida media < 6 años.
  * Cambio preventivo con RUL p10 ≤ 30 d o D̂ ≥ 0,8.
  * Es una ilustración: la comparación formal de políticas es la del OE4.
* **Etiqueta.** Todo el material lleva "datos simulados, parámetros de escenario".

## D-18 · 2026-12-04 · HMI móvil por WebVisu con ingreso de usuario (OE3, en curso)
* La HMI de operación/mantenimiento se sirve desde el runtime por **WebVisu** (puerto 8080) y se diseña para celular (ancho 360 px, escalado isotrópico, estilo *Flat 3.5.9.0*). Dirección en la red del laboratorio: `http://<IP Wi-Fi del PC>:8080/webvisu.htm` (`src/visualizacion/mostrar_direccion_hmi.bat` la calcula).
* Cuatro capas de uso: **VIS_Inicio** (ingreso con nombre), **VIS_Operacion** (estado, piso, posición, llamadas por piso), **VIS_Mantenimiento** (K1, K2, cadena de seguridad, alarmas, reconocer, modo y fin de mantenimiento) y **VIS_Registro** (últimos 10 ingresos). La navegación la decide el PLC con `VisuElems.CURRENTVISU`; sin sesión activa siempre vuelve a Inicio.
* Registro de accesos en `GVL_HMI.aRegistro` con hora local (biblioteca SysTimeRtc 3.5.5.0, UTC−5) y contador `udiIngresos`. El registro vive en memoria del PLC (se pierde al reiniciar el runtime); su persistencia queda pendiente.
* Entrada de texto por el teclado nativo del navegador (*Visualización Web → Default text input → Keyboard*).
* Limitación conocida: el runtime Control Win en modo demo se detiene a las ≈2 h ("license expired" en el celular); se reinicia con *Stop/Start PLC* desde la bandeja. No afecta los resultados.
* Pendiente: colores y estética, campo de texto dedicado, verificación de escritura FluidSIM → `GVL_FS.iEntradasFS` (DINT) tras reiniciar FluidSIM según D-16.

## D-19 · 2026-12-06 · FluidSIM solo lectura; contactos auxiliares emulados en Python (solución temporal)
* **Problema.** Con el proyecto B25, toda escritura de FluidSIM al PLC por OPC DA (módulo *FluidSIM Out* → `GVL_FS.iEntradasFS`) produce "Sync Write: the server cannot convert the data between the requested data type and the canonical data type" y pausa la simulación de FluidSIM.
* **Se descartó** (2026-12-06, 12:20–12:50): tipo INT, BYTE y DINT; descarga completa (Limpiar todo + descarga); *Optimized Layout* en lugar de *Compatibility Layout*; reinicio de FluidSIM y del servidor OPC DA; re-vinculación de ítems con *Browse*; y el módulo *Out* del circuito B21c que sí funcionó el 2026-12-04. Que falle también este último apunta a una propiedad del proyecto B25 (candidatos no probados: `{attribute 'qualified_only'}` en GVL_FS, *Support OPC UA features*), no a FluidSIM. La lectura PLC → FluidSIM (`bSalidasFS`, bobinas K1/K2) funciona.
* **Decisión.** Para la prueba integrada, la planta Python (`planta_3d_tiempo_real.py --contactos-python`) escribe `GVL_FS.iEntradasFS` como **contactos auxiliares ideales** (copia de los bits 0/1 de `bSalidasFS`, un ciclo de 50 ms de retardo) y la **cadena de seguridad** (casilla del panel). FluidSIM queda como visualizador del circuito eléctrico (`fluidsim/B25_circuito_traccion_lectura.ct`, sin módulo *Out*). El circuito completo se conserva en `fluidsim/B25_circuito_traccion.ct`.
* **Consecuencias.** La lógica del PLC no cambia: sigue exigiendo la confirmación del contactor y la cadena cerrada (alarmas b3/b4). La latencia orden → confirmación medida (≈ 62 ms) corresponde al enlace OPC UA y no incluye FluidSIM; la cifra con FluidSIM sigue siendo la de B21c (110–326 ms). Limitación declarada; queda como trabajo futuro identificar la causa.
* Además, el servidor OPC UA del runtime 3.5.9.10 rechaza la escritura del arreglo completo `GVL_HMI.aSolicitud` (BadEncodingError); las llamadas se escriben por elemento con *IndexRange*.

## D-20 · 2026-12-06 · HMI dual: operación en el celular, administración en PC y en el celular
* **HMI de operación (celular, WebVisu)**: VIS_Inicio, VIS_Operacion, VIS_Mantenimiento, VIS_Registro (D-18) y nueva **VIS_Admin** (contadores de exposición, ingresos, alarmas enclavadas, usuario activo, estado del PLC), a la que se entra desde VIS_Operacion (`GVL_HMI.xIrAdmin`, `iIrA = 4`).
* **HMI administrativa (PC, Python/Tk, `src/hmi_admin/`)**: solo lectura por OPC UA cada 0,25 s (R-04/R-11: no escribe en el PLC). Estado del PLC con color, indicadores clave, seguridad (K1, K2, cadena, finales de carrera, zona, obstáculo, mantenimiento, invariantes), tendencia de posición de 120 s coloreada por estado, hueco y llamadas, alarmas decodificadas (presentes/enclavadas), **vida consumida estimada por conteo** por mecanismo (E[D] = exposición / vida media de `config/degradacion.yaml`, con edad de la instalación ajustable; no es el pronóstico B24) y registro de accesos de la HMI móvil. Registra eventos en `results/B28_hmi_admin_<marca>/`. Modo `--demo` sin PLC, rotulado.
* Se publicaron en *Symbol configuration* todas las variables de GVL_HMI (antes faltaban `aRegistro`, `udiIngresos`, `sUsuarioActivo`, `xSesionActiva`).
* Se quitó del proyecto la *Visualización de destino* (TargetVisu): abría una ventana de pantalla completa en el PC al arrancar el PLC.

## D-21 · 2026-12-06 · Botonera completa: puertas, pasillo con sentido, pilotos y flags de falla
* **Botones de puerta** (`GVL_HMI.xBotonAbrir`, `xBotonCerrar`, pulsos que el PLC repone): Abrir en REPOSO abre en el piso actual; en CIERRE reabre sin contar reintento de obstáculo; en PUERTA_ABIERTA reinicia la espera. Cerrar termina la espera de 4 s. Los enclavamientos no cambian (la apertura sigue exigiendo cabina parada en zona).
* **Llamadas de pasillo con sentido** (`aLlamadaSubir[0..5]`, `aLlamadaBajar[0..5]`): el PLC las convierte en solicitud del piso y apaga el piloto al atenderla. El despacho sigue siendo "piso más cercano" (no colectivo selectivo); el sentido se informa y se registra.
* **Pilotos de estado** (`xPilReposo`, `xPilViaje`, `xPilPuertas`, `xPilFalla`, `xPilMant`, `xPilSubiendo`, `xPilBajando`) y **flags de falla** (`xFlPuertaTiempo`, `xFlFinalesPuerta`, `xFlDatoPlanta`, `xFlContactor`, `xFlCadena`, `xFlObstaculo`, `xFlSobrerrecorrido`, desde `dwAlarmas`) calculados en el PLC (sección 10 de PLC_PRG) para las HMI.
* Panel de pasillo en Python: Piso k (cabina), ▲/▼ por piso, Abrir/Cerrar y sentido de viaje. HMI administrativa: llamadas de pasillo y sentido en el hueco.

## D-22 · 2026-12-06 · OE4: Monte Carlo pareado de cinco políticas
* Modelo vectorizado por mecanismo con paso diario sobre el proceso gamma de `config/degradacion.yaml` (D-08, D-13); números aleatorios comunes entre políticas (pareado); 400 réplicas; calentamiento de 5 años con mantenimiento correctivo; horizontes de 5 y 10 años.
* Políticas (D-02): correctiva, preventiva por tablas (70 % de la vida media), basada en condición (umbrales 0,60 / 0,85 sobre D̂), predictiva + inventario (RUL p10 desde D̂, regla de pedido y sustitución de D-15) y contraste con la misma regla alimentada solo con la edad (guía §9.8).
* El error de D̂ usa la magnitud medida en B24 (MAE por mecanismo) como ruido AR(1). Costos, plazos y monitoreo en `config/politicas.yaml` (supuestos), con sensibilidad sobre plazo de repuesto, costo de parada y costo de monitoreo.
* Resultado principal (`results/B29_montecarlo_20261206_141727/LEEME.md`): la predictiva maximiza la disponibilidad (99,5 % a 10 años, −92 % de fallas frente a la correctiva); su ventaja de costo depende del costo de parada y del plazo de repuesto.

## D-23 · 2026-12-06 · Distribución de pantallas: botonera en VIS_Operacion y página de fallas con pilotos
* A pedido de la autora, toda la botonera de usuario va en **VIS_Operacion**:
  * los botones de pasillo ▲/▼ junto a cada piso (P5 solo ▼, P0 solo ▲), con «Cambio de color» sobre la misma variable para mostrar la llamada pendiente;
  * los indicadores ▲ SUBIENDO / ▼ BAJANDO (`xPilSubiendo`, `xPilBajando`);
  * los botones ◀▶ ABRIR PUERTA / ▶◀ CERRAR PUERTA (`xBotonAbrir`, `xBotonCerrar`);
  * el acceso a Fallas / Pilotos (`xIrFallas`).
* **VIS_Fallas** es la página de diagnóstico. Tiene cinco pilotos de estado (Reposo, Viaje, Puertas, Falla, Mant) y ocho lámparas rojas, una por flag de falla (D-21 más `xViolacionInvariante`), cada una con su rótulo. Abajo, la navegación Operación / Reconocer / Salir. También se llega desde VIS_Admin (botón FALLAS Y PILOTOS).
* Se activa «Emplear cadenas Unicode» en el gestor de visualización para que los símbolos se vean en el IDE y en la WebVisu. Requiere descarga completa (no basta el cambio en línea).
* Verificación: `docs/pruebas/B30_botonera_pilotos_fallas.md` (11/11).

## D-24 · 2026-12-07 · B32: indicadores de gestión en la HMI administrativa y matriz OE1 consolidada
* **HMI administrativa (OE3).** Nueva pestaña «Gestión del mantenimiento» (`src/hmi_admin/indicadores.py`), de solo lectura (R-04), con los indicadores que nombra el objetivo:
  * **Energía estimada**: energía de red por viaje = media de los seis casos de `results/B22_*/casos_traccion.csv` (≈ 5,5 Wh) más 150 W de auxiliares en espera (supuesto). Se muestra la de la sesión y la proyección diaria con 400 viajes/día, con tracción y auxiliares por separado (guía §3.4). Es estimación del modelo, no medición.
  * **Disponibilidad**: fracción del tiempo observado fuera de FALLO, MANTENIMIENTO y cadena abierta; al lado, la disponibilidad media de cada política en el Monte Carlo B29 (10 años) como referencia de escenario.
  * **Incertidumbre del pronóstico**: vida remanente P10–P50–P90 por mecanismo con la misma regla de la política predictiva de B29 (dispersión del proceso gamma sobre el daño estimado por conteo). Se informa la cobertura empírica del intervalo de 80 % de B24 como referencia.
  * **Aprovisionamiento**: fecha de pedido cuando P10 ≤ plazo (90 d) + margen (30 d), igual que en B29.
  * **Intervenciones de mantenimiento**: próximas sustituciones recomendadas (P10 ≤ 30 d) y entradas/salidas del modo mantenimiento del PLC registradas en la sesión.
  * Limitación declarada: la HMI no recibe el daño estimado por los sensores (eso queda en el núcleo B24); usa el daño por conteo de exposición, así que el intervalo solo refleja la variabilidad del desgaste futuro.
* **Matriz OE1** consolidada en `docs/matriz_OE1.xlsx`, generada desde los archivos versionados con `python -m src.analisis.generar_matriz_oe1`: matriz de 12 filas (9 mecanismos + 3 transversales), 12 restricciones R-01 a R-12 con requisito → decisión → prueba → evidencia, observabilidad, fichas de evidencia (E-01 y E-02 quedan pendientes de completar por la autora), ficha paramétrica y contrato de señales. R-12 (sobrerrecorrido) queda parcial: la señalización se revisó, el disparo no se probó.

## D-25 · 2026-12-07 · Revisión del encargo del tutor
* **Monte Carlo.** La parada se contabiliza día a día dentro del horizonte (carry-in desde el calentamiento; la parte posterior al corte se guarda como parada comprometida). Repuestos y mano de obra se registran el día del evento. Se reporta además la unión diaria de paradas. El contraste por edad recibe el mismo stock mínimo que la predictiva; el factor stock se mide con `predictiva_sin_stock` y `edad_sin_stock` (contraste anterior). La preventiva se denomina sintética (0,70 × vida media del generador). Campaña `results/B29_montecarlo_20261207_175227`; la anterior se conserva.
* **HMI administrativa.** Registro de sustituciones individual con supuesto de restauración perfecta y usuario como texto de la sesión WebVisu (no autenticado). Dato ausente o caducado no se pinta como sano; el tiempo sin observación no se imputa; un reinicio del contador no reduce la energía; misma edad para planta y HMI en los lanzadores combinados; el intervalo de la HMI no se presenta con la cobertura de B24.
* **Pendientes.** Prueba con PLC; marca de tiempo del servidor; permisos de solo lectura en el servidor OPC UA; calendario único del ascensor; preventiva con tablas independientes (decisión del asesor).

## D-26 · 2026-12-08 · Preventiva por tablas de fabricantes y normas (cierra D05)
* **Qué.** Nueva política `preventiva_tablas`: cada mecanismo se sustituye a un intervalo tomado de fabricantes o normas, independiente de las vidas del generador; pedido anticipado igual que la preventiva sintética (pide cuando faltan 90 días). La regla del 70 % se conserva como `preventiva_sintetica`. Intervalos y fuentes en `config/politicas.yaml`: aceite 18 meses (Torin; Hollister-Whitney B1150 Rev. D 2018), con 36 meses como sensibilidad; correa 12 años y rodillos 5 años (Mitsubishi D55007-A); contactores 3e6 maniobras (Fuji AEH281a, SC-0, 10 A); enclavamiento 1e6 ciclos (EN 81-50, sección 5.2, ensayo de durabilidad usado como intervalo conservador); rodamientos 12 500 h (Siemens 1FT7, 25 000 h a la mitad por inversiones frecuentes); devanado 20 000 h (vida térmica IEEE según Regal Rexnord); engranajes y motor de puertas sin cambio programado (SEW, factor de servicio 1; el modelo no tiene horas por ciclo de puerta).
* **Conversión.** Unidades de calendario con 365,25 días por año; unidades de exposición divididas por la tasa diaria del caso (0,8 h de motor, 800 maniobras y 400 ciclos de puerta por día). El intervalo se cuenta en días de servicio del mecanismo desde su última sustitución.
* **Hallazgo declarado.** En correa, contactores, rodamientos y devanado el intervalo de tabla es mayor que la vida media del modelo, por lo que la mayoría de esas piezas falla antes del cambio programado; en devanado y rodamientos el intervalo supera el horizonte. En aceite, rodillos y enclavamiento el intervalo es menor que la vida media. Las vidas del modelo no se cambian.
* **Campaña.** `results/B29_montecarlo_20261208_124552`, semilla 20261206, 400 réplicas, ocho políticas. Las siete políticas anteriores reproducen exactamente la campaña B29_montecarlo_20261207_175227 (diferencia 0 en resumen.csv).

## D-27 · 2026-12-08 · Decisiones de la autora tras las pruebas con el PLC (B35)
* **Edad en la prueba de tres aplicaciones.** Se usa 1 año. Con 3 años y semilla 7 los rodillos fallan en el calentamiento sin mantenimiento; se declara como limitación que la planta simula choques que la HMI, por conteo de exposición, no ve.
* **Criterio de E2 y E3 en B34.** El límite de paro pasa a T_CONF_KM + 250 ms = 1 250 ms, porque el PLC espera 1 s antes de declarar la falla del contactor; se aclara en el documento. E4 y E5 conservan 1 000 ms. Con las mediciones del 8 de diciembre (1 122 y 1 121 ms) E2 y E3 cumplen; queda pendiente repetirlos con el script corregido.
* **Registro de prueba.** Se borró la sustitución de prueba de `data/registro_sustituciones.json`. En pruebas futuras el ingreso a la WebVisu se hace con el usuario «Judith».

## D-28 · 2026-12-08 · Permisos de solo lectura en el servidor OPC UA (encargo D07) y repetición B28 con permisos
* **Qué.** En el proyecto B25 se añadió `{attribute 'symbol' := 'read'}` a GVL_Ordenes completo, a GVL_HMI completo y a `GVL_FS.bSalidasFS`; en GVL_HMI quedan en lectura y escritura solo las entradas que escriben la planta y los paneles de prueba: `aSolicitud`, `aLlamadaSubir`, `aLlamadaBajar`, `xBotonAbrir`, `xBotonCerrar`, `xReconocer`, `xModoMantenimiento`, `xFinMantenimiento` y `xModoPrueba`. GVL_Planta y `GVL_FS.iEntradasFS` siguen escribibles. La WebVisu no usa OPC UA y no se afecta. Transferido por cambio en línea con actualización del proyecto de arranque; 0 errores de compilación.
* **Prueba B36.** `py -m src.adaptadores.prueba_permisos_opcua`: 65 de 65 variables con el acceso esperado; las 6 escrituras de prueba sobre salidas del PLC, que escriben el mismo valor leído, fueron rechazadas con BadNotWritable. Registro `results/B36_permisos_opcua_20261208_141541.json`. Límite: es un permiso por variable para todos los clientes, no una política de usuarios ni de cifrado del servidor.
* **B28 con permisos.** Tras un reset en caliente que limpió el indicador de invariante enclavado desde la inyección E3 de B34, la prueba de tres aplicaciones con edad de un año aprobó: 4 de 4 viajes, nivelación máxima 8,15 mm, latencia de 61 a 64 ms, 0 alarmas y sin violación. Registros `results/B27_planta3d_20261208_142149/` y `results/B28_log_prueba.txt`. La corrida anterior con permisos, `B27_planta3d_20261208_141656`, completó los 4 viajes pero quedó no aprobada solo por ese indicador enclavado.
* **Captura B35.** Pestaña de gestión de la HMI administrativa con la energía corregida, 5,56 kWh/día, tomada al terminar esa prueba; se publica solo el recorte `docs/evidencias/B35_hmi_gestion_recorte.jpg` porque la captura completa muestra otra ventana del equipo.
* **Pendiente.** La WebVisu mostró «License Expired» tras dos horas del runtime de prueba; el ingreso como Judith y la repetición de E2 y E3 quedan para el equipo de la universidad.

## D-29 · 2026-12-08 · Costos en pesos colombianos, referencias de acceso abierto y anexo virtual
* **Costos.** Por indicación del tutor, los costos del Monte Carlo se presentan en COP multiplicando los valores de escenario por 680 COP. El factor se ancló en el precio de un contactor tripolar de 25 A en Mercado Libre Colombia (≈ 136 000 COP frente a 200 unidades) y se contrastó con el salario de técnicos de ascensores en Bogotá (1,9 a 2,2 millones de COP al mes, Computrabajo): la hora técnica queda en 27 200 COP, ≈ 2,4 veces el salario por hora. Parada (81 600 COP/día) y monitoreo (272 000 COP/año) son supuestos sin fuente directa. Como el costo es lineal en los precios, el factor único reescala resultados e intervalos sin cambiar el orden; la campaña B29_montecarlo_20261208_124552 no se repite.
* **Referencias.** Se retiraron las fuentes de pago señaladas por la autora (ISO, IEC 60947-4-1, EN 13306, libros y artículos sin versión abierta) y se usan versiones abiertas cuando existen (arXiv, repositorios institucionales, HAL).
* **Anexo virtual.** La tabla del contrato de señales sale del documento y queda en config/contrato_senales.yaml.

## D-30 · 2026-12-09 · FluidSIM 6 en el lazo y caducidad del dato de planta a 1 500 ms (equipo con licencias del laboratorio)
* **FluidSIM 6.** En el equipo del laboratorio (UTBPSP1102EP-06, FluidSIM 6, CODESYS V3.5 SP9 Patch 1, runtime 3.5.9.10, Python 3.11.9) el circuito completo `fluidsim/B25_circuito_traccion.prj` (formato FluidSIM 6; la versión 4.2 sigue en `B25_circuito_traccion.ct`) conecta *FluidSIM In* a `GVL_FS.bSalidasFS` y *FluidSIM Out* a `GVL_FS.iEntradasFS` por OPC DA (`CoDeSys.OPC.DA`, conexión `PLC_GW3` apuntada por nombre al PLC del equipo; búfer de eventos desactivado). La escritura FluidSIM → PLC funcionó sin el error "Sync Write" de FluidSIM 4.2: con la planta emulada del PLC, `iEntradasFS` = 4 en reposo (cadena) y 6 con K2. Se levanta la solución temporal de D-19: la planta 3D corre **sin** `--contactos-python`.
* **Problema.** Las primeras corridas con FluidSIM 6 fallaron por "dato de planta caducado" (b2): el bucle de Python se detenía hasta 1,14 s cada ~9 s. Diagnóstico (`src/adaptadores/diag_pausas_opcua.py`, `results/diag_pausas_*`): el enlace OPC UA solo, 1 455 ciclos sin pausas (lectura ≤ 7 ms, escritura ≤ 14 ms); la planta 3D sin PLC sí se pausaba, con o sin el panel. La causa está en el proceso del visor 3D en ese equipo, no en FluidSIM ni en el PLC.
* **Decisión (de la autora).** `GVL_Param.T_CADUCIDAD` pasa de 500 ms a **1 500 ms** (proyecto B25 compilado, cargado con cambio en línea y como aplicación de arranque). Sigue detectando una planta detenida, con margen sobre las pausas medidas.
* **Resultado.** Corrida `results/B27_planta3d_20261209_132233`: 4/4 viajes (3, 0, 5, 2), nivelación máxima 8,20 mm, confirmación del contactor a través de FluidSIM 6 en 94 a 266 ms, 0 alarmas, sin violación de invariantes. En esa corrida, iniciada sin ventanas sobrantes de corridas previas, la pausa máxima de Python fue 0,22 s; el aumento de la caducidad queda como margen.
* **Observaciones.** El runtime se detuvo una vez al suspender el PC (Stop/Start PLC); tras reiniciar el PLC hay que detener e iniciar la simulación de FluidSIM. El control remoto del asistente no puede ejecutar scripts: los lanzadores los arranca la autora.
