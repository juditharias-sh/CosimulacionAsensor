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
