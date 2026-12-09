// Parámetros de la lógica (deben coincidir con config/parametros_caso.yaml)
{attribute 'qualified_only'}
VAR_GLOBAL CONSTANT
	N_PISOS        : INT  := 6;
	ALTURA_PISO    : REAL := 2.7;      // m
	TOL_NIVEL      : REAL := 0.01;     // m, tolerancia de nivelación
	VEL_PARADO     : REAL := 0.005;    // m/s
	T_CADUCIDAD    : TIME := T#1500MS; // dato de planta sin cambio de lote (antes 500 ms; D-30: pausas de hasta 1,14 s del visor 3D en el equipo del laboratorio)
	T_PUERTA_MAX   : TIME := T#6S;     // supervisión de movimiento de puertas
	T_CONF_KM      : TIME := T#500MS;  // supervisión de confirmación de contactores
	T_ESPERA_ABIERTA : TIME := T#4S;
	MAX_REINTENTOS : INT  := 3;        // reaperturas por obstáculo antes de fallo
END_VAR
