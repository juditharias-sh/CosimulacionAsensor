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
