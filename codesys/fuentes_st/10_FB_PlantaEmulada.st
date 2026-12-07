// Planta y circuito EMULADOS dentro del PLC solo para probar la lógica (rótulo: prueba de lógica).
// No reemplaza al modelo de Python ni al circuito de FluidSIM. Permite inyectar fallos.
FUNCTION_BLOCK FB_PlantaEmulada
VAR_INPUT
	xSubir, xBajar, xAbrir, xCerrar : BOOL;
	// inyección de fallos
	xInyObstaculo     : BOOL;
	xInyConflictoFC   : BOOL;
	xInyCongelarLote  : BOOL;
	xInyKMSinConf     : BOOL;
	xInyCadenaAbierta : BOOL;
END_VAR
VAR_OUTPUT
	udiIdLote : UDINT;
	rPos      : REAL;
	rVel      : REAL;
	xEnZona, xFCAbierta, xFCCerrada, xObstaculo : BOOL;
	xConfKMSubir, xConfKMBajar, xCadena : BOOL;
END_VAR
VAR
	tAnt      : TIME;
	rDt       : REAL;
	rPuerta   : REAL := 0.0;   // 0 cerrada .. 1 abierta
	tonKMS, tonKMB : TON;
	rResto    : REAL;
	xInit     : BOOL;
END_VAR
// ---- cuerpo
IF NOT xInit THEN tAnt := TIME(); xInit := TRUE; END_IF
rDt := TIME_TO_REAL(TIME() - tAnt) / 1000.0;
tAnt := TIME();
IF rDt > 0.2 THEN rDt := 0.2; END_IF
// contactores: confirman 50 ms después de la orden (salvo fallo inyectado)
tonKMS(IN := xSubir AND NOT xInyKMSinConf, PT := T#50MS);
tonKMB(IN := xBajar AND NOT xInyKMSinConf, PT := T#50MS);
xConfKMSubir := tonKMS.Q;
xConfKMBajar := tonKMB.Q;
// cabina: velocidad constante 1 m/s mientras confirma un contactor (emulación simple)
IF xConfKMSubir THEN
	rVel := 1.0;
ELSIF xConfKMBajar THEN
	rVel := -1.0;
ELSE
	rVel := 0.0;
END_IF
rPos := rPos + rVel * rDt;
rResto := rPos - REAL_TO_INT(rPos / 2.7) * 2.7;
xEnZona := ABS(rResto) < 0.05;
// puerta: 0.4 por segundo
IF xAbrir AND NOT xCerrar THEN
	rPuerta := MIN(1.0, rPuerta + 0.4 * rDt);
ELSIF xCerrar AND NOT xAbrir AND NOT xInyObstaculo THEN
	rPuerta := MAX(0.0, rPuerta - 0.4 * rDt);
END_IF
xFCAbierta := (rPuerta >= 0.999) OR xInyConflictoFC;
xFCCerrada := rPuerta <= 0.001;
xObstaculo := xInyObstaculo;
xCadena := xFCCerrada AND NOT xInyCadenaAbierta;
IF NOT xInyCongelarLote THEN
	udiIdLote := udiIdLote + 1;
END_IF
