# Registro de supuestos de escenario

Generado automáticamente desde `config/parametros_caso.yaml` y `config/degradacion.yaml` (`python -m src.analisis.generar_supuestos`). No editar a mano: editar el YAML y regenerar.

**Regla (guía §2.2):** un supuesto se declara antes de conocer resultados, no se presenta como promedio del sector y se somete a sensibilidad. Cuando un valor obtenga fuente, cambiar su `origen` a `manual` o `calculado` y registrar la ficha de evidencia en la matriz OE1.

## Parámetros del caso

| Sección | Parámetro | Valor | Unidad | Origen | Nota |
|---|---|---|---|---|---|
| edificio | n_paradas | 6 | - | supuesto | Residencial de 6 niveles |
| edificio | altura_piso | 2.7 | m | supuesto |  |
| cabina | masa_cabina | 600.0 | kg | supuesto |  |
| cabina | carga_nominal | 450.0 | kg | supuesto | 6 personas x 75 kg |
| cabina | factor_compensacion | 0.5 | - | supuesto | m_cw = m_c + k*Q |
| cabina | friccion_guias | 120.0 | N | supuesto | Fuerza de rozamiento total en guías, constante |
| cabina | masa_cables | 0.0 | kg | supuesto | Desbalance de cables despreciado; limitación declarada |
| traccion | radio_polea | 0.2 | m | supuesto |  |
| traccion | suspension | 1 | - | supuesto | 1:1 |
| traccion | relacion_reductor | 37.0 | - | supuesto |  |
| traccion | eficiencia_reductor | 0.85 | - | supuesto | Igual en ambos sentidos de flujo (simplificación) |
| traccion | inercia_motor | 0.05 | kg*m^2 | supuesto | Motor + volante referido al eje rápido |
| traccion | inercia_polea | 1.2 | kg*m^2 | supuesto |  |
| traccion | potencia_motor | 5.5 | kW | supuesto |  |
| traccion | pares_polos | 2 | - | supuesto |  |
| traccion | tension_linea | 220.0 | V | supuesto | Trifásica, red residencial |
| traccion | frecuencia_red | 60.0 | Hz | supuesto | Colombia |
| traccion | eficiencia_motor | 0.88 | - | supuesto | Nominal; el modelo la reduce a carga parcial |
| traccion | eficiencia_variador | 0.96 | - | supuesto |  |
| traccion | regenerativo | False | - | supuesto | Energía regenerada se disipa en resistencia de frenado |
| traccion | potencia_auxiliar | 150.0 | W | supuesto | Variador en espera + iluminación de cabina |
| perfil_viaje | velocidad_nominal | 1.0 | m/s | supuesto |  |
| perfil_viaje | aceleracion_max | 0.8 | m/s^2 | supuesto |  |
| perfil_viaje | jerk_max | 1.0 | m/s^3 | supuesto |  |
| puertas | ancho_paso | 0.8 | m | supuesto | Apertura central: cada hoja recorre 0.40 m |
| puertas | masa_hojas | 60.0 | kg | supuesto | Hojas de cabina + piso arrastradas |
| puertas | tiempo_apertura | 2.5 | s | supuesto |  |
| puertas | tiempo_cierre | 3.0 | s | supuesto |  |
| puertas | friccion_rodillos | 15.0 | N | supuesto |  |
| puertas | radio_polea_operador | 0.03 | m | supuesto |  |
| puertas | reduccion_operador | 10.0 | - | supuesto |  |
| puertas | motor_kt | 0.06 | N*m/A | supuesto | Motor DC del operador |
| puertas | motor_resistencia | 2.0 | ohm | supuesto |  |
| puertas | tension_operador | 24.0 | V | supuesto |  |
| puertas | tiempo_espera_abierta | 4.0 | s | supuesto |  |
| logistica | plazo_repuesto | 90 | dias | supuesto | Referencia de escenario (guía §1.3); se somete a sensibilidad |
| uso | viajes_dia | 400 | viajes/dia | supuesto | Edificio residencial de 6 paradas; reloj calendario = viajes / viajes_dia (guía §7.5). Se somete a sensibilidad |
| uso | maniobras_por_viaje | 2.0 | - | supuesto | Cierre de contactor de dirección + freno por viaje |
| uso | ciclos_puerta_por_viaje | 1.0 | - | supuesto |  |

## Mecanismos de degradación (proceso gamma)

| Mecanismo | Conjunto | Reloj | Vida media | Regularidad | Acelerador | Efectos en la planta | Origen | Nota |
|---|---|---|---|---|---|---|---|---|
| T01_engranajes | traccion | horas_motor | 6000 | 8.0 | 1.5 | perdida_eficiencia=0.08, vibracion_engrane=4.0 | supuesto |  |
| T02_aceite | traccion | horas_motor | 1500 | 15.0 | 1.0 | perdida_eficiencia=0.03, aumento_temperatura=15.0 | supuesto | D=1: aceite fuera de especificación; no es falla del reductor |
| T03_rodamientos | traccion | horas_motor | 3500 | 5.0 | 3.0 | vibracion_defecto=6.0 | supuesto | Exponente 3: forma de la ley de vida de rodamientos |
| T04_devanado | traccion | horas_motor | 8000 | 10.0 | 2.0 | perdida_eficiencia_motor=0.05, desbalance_corriente=0.1 | supuesto |  |
| T05_contactores | traccion | maniobras | 1.0e6 | 6.0 | 1.0 | retardo_cierre_base_s=0.03, retardo_cierre_extra_s=0.06 | supuesto | Referenciar vida eléctrica AC-3 de hoja técnica |
| P01_motor_puerta | puertas | ciclos_puerta | 1.5e6 | 8.0 | 1.0 | perdida_kt=0.25 | supuesto |  |
| P02_correa | puertas | ciclos_puerta | 1.0e6 | 6.0 | 1.0 | aumento_tiempo_ciclo=0.25 | supuesto | Choques aleatorios con magnitud 2-14 %, forma tomada de la descripción del reto PHM Europe 2026 (degradación de posición de puerta); sin datos de ese reto |
| P03_rodillos | puertas | ciclos_puerta | 8.0e5 | 5.0 | 1.5 | aumento_friccion=3.0 | supuesto |  |
| P04_contacto_enclavamiento | puertas | ciclos_puerta | 2.0e6 | 6.0 | 1.0 | prob_apertura_espuria_base=1e-06, prob_apertura_espuria_max=0.002 | supuesto |  |

## Supuestos del modelo (no numéricos)

- Tracción: aproximación de par y eficiencia; eficiencia del reductor igual en ambos sentidos; desbalance de cables despreciado; accionamiento no regenerativo (D-07).
- Corriente externa estimada desde la potencia de red con tensión 220 V y factor de potencia 0,85 (energía estimada, guía §3.4).
- Vibración y temperatura: firmas sintetizadas con amplitudes dependientes del daño; no es simulación espectral (D-07).
- Planta emulada en el PLC (FB_PlantaEmulada): cabina a 1 m/s constante y puerta a 0,4/s, solo para pruebas de lógica (D-10).
