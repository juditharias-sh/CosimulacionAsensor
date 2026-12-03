// Secuencia automática de la matriz mínima de pruebas (guía §5.3) sobre la planta EMULADA.
// Rótulo de evidencia: prueba de lógica PLC (no prueba de integración con Python/FluidSIM).
// Uso: en línea, escribir xIniciar := TRUE. Resultados en aRes[1..8]: 0 pendiente, 1 OK, 2 FALLA.
//  1 Arranque y viaje nominal          5 Pérdida de dato (lote congelado)
//  2 Marcha pedida con puerta abierta  6 Actuador (contactor) sin confirmación
//  3 Obstrucción durante cierre        7 Reinicio y reconocimiento
//  4 Señales de posición contradictorias 8 Intervención de mantenimiento
PROGRAM PRG_Pruebas
VAR
	xIniciar    : BOOL;
	xTerminado  : BOOL;
	xInvarianteOK : BOOL;
	aRes        : ARRAY[1..8] OF INT;
	tDeteccionDato : TIME;      // T5: tiempo hasta FALLO por dato caducado
	tDeteccionKM   : TIME;      // T6: tiempo hasta FALLO por contactor
	iPaso, iPasoAnt : INT;
	tonPaso     : TON;
	tEnPaso     : TIME;
	iReintAnt   : INT;
	xMarchaConPuerta, xT7a, xMov, xT8a : BOOL;
	k           : INT;
END_VAR
// ================= cuerpo =================
IF iPaso <> iPasoAnt THEN
	tonPaso(IN := FALSE);
	iPasoAnt := iPaso;
END_IF
tonPaso(IN := TRUE, PT := T#120S);
tEnPaso := tonPaso.ET;

CASE iPaso OF
0:
	IF xIniciar THEN
		xIniciar := FALSE; xTerminado := FALSE;
		FOR k := 1 TO 8 DO aRes[k] := 0; END_FOR
		GVL_HMI.xViolacionInvariante := FALSE;
		iPaso := 10;
	END_IF

// ---- T1 viaje nominal 0 -> 3 y apertura
10:
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN
		GVL_HMI.aSolicitud[3] := TRUE; iPaso := 11;
	ELSIF tEnPaso > T#10S THEN aRes[1] := 2; iPaso := 20; END_IF
11:
	IF (PLC_PRG.eEstado = E_Estado.PUERTA_ABIERTA) AND (GVL_HMI.iPisoActual = 3)
	   AND (ABS(GVL_Planta.rPosCabina - 8.1) < 0.05) THEN
		aRes[1] := 1; iPaso := 20;
	ELSIF (PLC_PRG.eEstado = E_Estado.FALLO) OR (tEnPaso > T#30S) THEN
		aRes[1] := 2; iPaso := 20;
	END_IF

// ---- T2 llamada a otro piso con puerta abierta: no debe haber marcha hasta cerrar
20:
	GVL_HMI.aSolicitud[0] := TRUE; xMarchaConPuerta := FALSE; iPaso := 21;
21:
	IF (GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar) AND NOT GVL_Planta.xPuertaCerradaFC THEN
		xMarchaConPuerta := TRUE;
	END_IF
	IF (PLC_PRG.eEstado = E_Estado.PUERTA_ABIERTA) AND (GVL_HMI.iPisoActual = 0) THEN
		aRes[2] := SEL(xMarchaConPuerta, 1, 2); iPaso := 30;
	ELSIF (PLC_PRG.eEstado = E_Estado.FALLO) OR (tEnPaso > T#40S) THEN
		aRes[2] := 2; iPaso := 30;
	END_IF

// ---- T3 obstáculo durante el cierre
30:
	IF PLC_PRG.eEstado = E_Estado.CIERRE THEN
		iReintAnt := GVL_HMI.iReintentosPuerta; PLC_PRG.xInyObstaculo := TRUE; iPaso := 31;
	ELSIF tEnPaso > T#15S THEN aRes[3] := 2; iPaso := 40; END_IF
31:
	IF ((PLC_PRG.eEstado = E_Estado.APERTURA) OR (PLC_PRG.eEstado = E_Estado.PUERTA_ABIERTA))
	   AND (GVL_HMI.iReintentosPuerta > iReintAnt) AND NOT GVL_Ordenes.xOrdenCerrar THEN
		PLC_PRG.xInyObstaculo := FALSE; iPaso := 32;
	ELSIF tEnPaso > T#5S THEN
		PLC_PRG.xInyObstaculo := FALSE; aRes[3] := 2; iPaso := 40;
	END_IF
32:
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN
		aRes[3] := 1; iPaso := 40;
	ELSIF (PLC_PRG.eEstado = E_Estado.FALLO) OR (tEnPaso > T#20S) THEN
		aRes[3] := 2; iPaso := 40;
	END_IF

// ---- T4 finales de carrera contradictorios
40:
	PLC_PRG.xInyConflictoFC := TRUE; iPaso := 41;
41:
	IF (PLC_PRG.eEstado = E_Estado.FALLO) AND ((GVL_HMI.dwAlarmas AND 16#2) <> 0)
	   AND NOT (GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar OR GVL_Ordenes.xOrdenAbrir OR GVL_Ordenes.xOrdenCerrar) THEN
		aRes[4] := 1; iPaso := 42;
	ELSIF tEnPaso > T#1S THEN aRes[4] := 2; iPaso := 42; END_IF
42:
	PLC_PRG.xInyConflictoFC := FALSE; IF tEnPaso > T#200MS THEN GVL_HMI.xReconocer := TRUE; iPaso := 43; END_IF  // corrida 2: reconocer 200 ms después de retirar la causa
43:
	GVL_HMI.xReconocer := FALSE;
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN iPaso := 50;
	ELSIF tEnPaso > T#10S THEN aRes[4] := 2; iPaso := 50; END_IF

// ---- T5 dato de planta congelado
50:
	PLC_PRG.xInyCongelarLote := TRUE; iPaso := 51;
51:
	IF (PLC_PRG.eEstado = E_Estado.FALLO) AND ((GVL_HMI.dwAlarmas AND 16#4) <> 0) THEN
		tDeteccionDato := tEnPaso;
		aRes[5] := SEL(tEnPaso <= T#800MS, 2, 1); iPaso := 52;
	ELSIF tEnPaso > T#2S THEN aRes[5] := 2; iPaso := 52; END_IF
52:
	PLC_PRG.xInyCongelarLote := FALSE;
	IF tEnPaso > T#200MS THEN GVL_HMI.xReconocer := TRUE; iPaso := 53; END_IF
53:
	GVL_HMI.xReconocer := FALSE;
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN iPaso := 60;
	ELSIF tEnPaso > T#10S THEN aRes[5] := 2; iPaso := 60; END_IF

// ---- T6 contactor sin confirmación durante un viaje
60:
	PLC_PRG.xInyKMSinConf := TRUE; GVL_HMI.aSolicitud[2] := TRUE; iPaso := 61;
61:
	IF (PLC_PRG.eEstado = E_Estado.FALLO) AND ((GVL_HMI.dwAlarmas AND 16#8) <> 0)
	   AND NOT GVL_Ordenes.xOrdenSubir AND NOT GVL_Ordenes.xOrdenBajar THEN
		tDeteccionKM := tEnPaso; aRes[6] := 1; iPaso := 62;
	ELSIF tEnPaso > T#3S THEN aRes[6] := 2; iPaso := 62; END_IF

// ---- T7 reconocer con la causa presente no sale de FALLO; sin causa sí, y sin marcha inesperada
62:
	PLC_PRG.xInyKMSinConf := FALSE; PLC_PRG.xInyConflictoFC := TRUE; xT7a := FALSE; iPaso := 63;
63:
	IF tEnPaso > T#200MS THEN GVL_HMI.xReconocer := TRUE; iPaso := 64; END_IF
64:
	GVL_HMI.xReconocer := FALSE;
	IF tEnPaso > T#300MS THEN
		xT7a := (PLC_PRG.eEstado = E_Estado.FALLO) AND ((GVL_HMI.dwAlarmas AND 16#2) <> 0);
		PLC_PRG.xInyConflictoFC := FALSE; iPaso := 65;
	END_IF
65:
	IF tEnPaso > T#200MS THEN GVL_HMI.xReconocer := TRUE; iPaso := 66; END_IF
66:
	GVL_HMI.xReconocer := FALSE;
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN xMov := FALSE; iPaso := 67;
	ELSIF tEnPaso > T#5S THEN aRes[7] := 2; iPaso := 70; END_IF
67:
	IF GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar THEN xMov := TRUE; END_IF
	IF tEnPaso > T#2S THEN
		aRes[7] := SEL(xT7a AND NOT xMov AND (PLC_PRG.eEstado = E_Estado.REPOSO), 2, 1); iPaso := 70;
	END_IF

// ---- T8 mantenimiento: inmovilización y retorno controlado
70:
	GVL_HMI.xModoMantenimiento := TRUE; iPaso := 71;
71:
	IF PLC_PRG.eEstado = E_Estado.MANTENIMIENTO THEN
		GVL_HMI.aSolicitud[4] := TRUE; iPaso := 72;
	ELSIF tEnPaso > T#2S THEN aRes[8] := 2; GVL_HMI.xModoMantenimiento := FALSE; iPaso := 90; END_IF
72:
	IF tEnPaso > T#1S THEN
		xT8a := (PLC_PRG.eEstado = E_Estado.MANTENIMIENTO) AND NOT GVL_HMI.aSolicitud[4]
		        AND NOT (GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar OR GVL_Ordenes.xOrdenAbrir);
		GVL_HMI.xModoMantenimiento := FALSE; GVL_HMI.xFinMantenimiento := TRUE; iPaso := 73;
	END_IF
73:
	GVL_HMI.xFinMantenimiento := FALSE;
	IF PLC_PRG.eEstado = E_Estado.REPOSO THEN
		aRes[8] := SEL(xT8a, 2, 1); iPaso := 90;
	ELSIF tEnPaso > T#5S THEN aRes[8] := 2; iPaso := 90; END_IF

90:
	xInvarianteOK := NOT GVL_HMI.xViolacionInvariante;
	xTerminado := TRUE;
	iPaso := 0;
END_CASE
