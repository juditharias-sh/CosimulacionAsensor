// Entradas del PLC. Productor: Python (planta) y FluidSIM (circuito), ver contrato de señales.
// En modo de prueba (GVL_HMI.xModoPrueba) las escribe FB_PlantaEmulada: prueba de lógica, no de integración.
{attribute 'qualified_only'}
VAR_GLOBAL
	udiIdLote        : UDINT;   // lote de publicación de la planta
	rPosCabina       : REAL;    // m
	rVelCabina       : REAL;    // m/s
	xEnZonaPuerta    : BOOL;
	xPuertaAbiertaFC : BOOL;
	xPuertaCerradaFC : BOOL;
	xObstaculo       : BOOL;
	// circuito eléctrico (FluidSIM, en espera de licencia)
	xConfKMSubir     : BOOL;
	xConfKMBajar     : BOOL;
	xCadenaSeguridad : BOOL;
END_VAR
