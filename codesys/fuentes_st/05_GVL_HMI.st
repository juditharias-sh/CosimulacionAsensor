// Interfaz con la HMI técnica y contadores de supervisión.
// El monitor predictivo NO escribe aquí (restricción R-04/R-11): solo la HMI técnica y las pruebas.
{attribute 'qualified_only'}
VAR_GLOBAL
	aSolicitud        : ARRAY[0..5] OF BOOL;  // llamadas de piso
	xModoMantenimiento: BOOL;
	xFinMantenimiento : BOOL;
	xReconocer        : BOOL;
	xModoPrueba       : BOOL := TRUE;   // TRUE: planta emulada en el PLC (prueba de lógica)
	dwAlarmasActivas  : DWORD;          // condiciones presentes
	dwAlarmas         : DWORD;          // enclavadas hasta reconocer
	xAvisoMarchaRechazada : BOOL;
	iPisoActual       : INT;
	iReintentosPuerta : INT;
	// contadores de exposición (reloj de exposición)
	udiViajes         : UDINT;
	udiCiclosPuerta   : UDINT;
	udiManiobrasKM    : UDINT;
	// monitor de invariantes: se pone TRUE si alguna vez se viola un enclavamiento
	xViolacionInvariante : BOOL;
END_VAR
