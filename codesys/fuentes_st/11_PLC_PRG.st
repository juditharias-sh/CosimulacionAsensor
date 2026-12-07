// Coordinador del ascensor: estados, permisos, enclavamientos, alarmas y contadores.
// Invariantes (guía §5.2): marcha solo con puerta cerrada, cadena cerrada y dato válido;
// apertura solo parado en zona; órdenes opuestas excluyentes; fallo -> todas las órdenes en FALSE;
// reconocer no elimina la causa; tras reinicio no hay marcha sin nueva solicitud.
PROGRAM PLC_PRG
VAR
	eEstado      : E_Estado := E_Estado.INICIALIZACION;
	fbPlanta     : FB_PlantaEmulada;
	fbAdq        : FB_Adquisicion;
	fbPuertas    : FB_Puertas;
	fbTraccion   : FB_Traccion;
	fbAlarmas    : FB_Alarmas;
	tonEspera    : TON;
	xDatoOK, xParado, xFalloCritico : BOOL;
	xPedirAbrir, xPedirCerrar, xPedirSubir, xPedirBajar : BOOL;
	xPermisoMarcha, xPermisoApertura : BOOL;
	rDestino     : REAL;
	i            : INT;
	iMejor       : INT;
	dwCond       : DWORD;
	xMantAnt, xSubirAnt, xBajarAnt, xCerradaAnt, xConfSAnt, xConfBAnt : BOOL;
END_VAR
VAR_INPUT
	// inyección de fallos para PRG_Pruebas (solo actúan sobre la planta emulada, modo prueba)
	xInyObstaculo, xInyConflictoFC, xInyCongelarLote, xInyKMSinConf, xInyCadenaAbierta : BOOL;
END_VAR
// ================= cuerpo =================
GVL_Ordenes.udiLatido := GVL_Ordenes.udiLatido + 1;

// ---- 1. Entradas: planta emulada (prueba de lógica) o planta/circuito externos
IF GVL_HMI.xModoPrueba THEN
	fbPlanta(xSubir := GVL_Ordenes.xOrdenSubir, xBajar := GVL_Ordenes.xOrdenBajar,
	         xAbrir := GVL_Ordenes.xOrdenAbrir, xCerrar := GVL_Ordenes.xOrdenCerrar,
	         xInyObstaculo := xInyObstaculo, xInyConflictoFC := xInyConflictoFC,
	         xInyCongelarLote := xInyCongelarLote, xInyKMSinConf := xInyKMSinConf,
	         xInyCadenaAbierta := xInyCadenaAbierta);
	GVL_Planta.udiIdLote := fbPlanta.udiIdLote;
	GVL_Planta.rPosCabina := fbPlanta.rPos;
	GVL_Planta.rVelCabina := fbPlanta.rVel;
	GVL_Planta.xEnZonaPuerta := fbPlanta.xEnZona;
	GVL_Planta.xPuertaAbiertaFC := fbPlanta.xFCAbierta;
	GVL_Planta.xPuertaCerradaFC := fbPlanta.xFCCerrada;
	GVL_Planta.xObstaculo := fbPlanta.xObstaculo;
	GVL_Planta.xConfKMSubir := fbPlanta.xConfKMSubir;
	GVL_Planta.xConfKMBajar := fbPlanta.xConfKMBajar;
	GVL_Planta.xCadenaSeguridad := fbPlanta.xCadena;
END_IF
GVL_Ordenes.udiIdLoteEco := GVL_Planta.udiIdLote;

// ---- 2. Adquisición y estado derivado
fbAdq(udiIdLote := GVL_Planta.udiIdLote, tCaducidad := GVL_Param.T_CADUCIDAD, xHabilitar := TRUE);
xDatoOK := fbAdq.xDatoValido;
xParado := ABS(GVL_Planta.rVelCabina) < GVL_Param.VEL_PARADO;
GVL_HMI.iPisoActual := LIMIT(0, REAL_TO_INT(GVL_Planta.rPosCabina / GVL_Param.ALTURA_PISO), GVL_Param.N_PISOS - 1);

// reconocer en FALLO reinicia el contador de reaperturas (la causa física se reevalúa abajo)
IF GVL_HMI.xReconocer AND (eEstado = E_Estado.FALLO) THEN
	GVL_HMI.iReintentosPuerta := 0;
END_IF

// ---- 3. Condiciones de alarma (bit -> causa)
dwCond := 0;
IF fbPuertas.xFalloTiempo THEN dwCond := dwCond OR 16#0001; END_IF          // b0 puerta fuera de tiempo
IF fbPuertas.xFalloConflicto THEN dwCond := dwCond OR 16#0002; END_IF       // b1 finales contradictorios
IF NOT xDatoOK THEN dwCond := dwCond OR 16#0004; END_IF                      // b2 dato de planta caducado
IF fbTraccion.xFalloConf THEN dwCond := dwCond OR 16#0008; END_IF           // b3 contactor sin confirmación
IF (eEstado = E_Estado.MARCHA) AND NOT GVL_Planta.xCadenaSeguridad THEN
	dwCond := dwCond OR 16#0010;                                              // b4 cadena abierta en marcha
END_IF
IF GVL_HMI.iReintentosPuerta > GVL_Param.MAX_REINTENTOS THEN dwCond := dwCond OR 16#0020; END_IF  // b5 obstáculo persistente
IF (GVL_Planta.rPosCabina < -0.2) OR (GVL_Planta.rPosCabina > (INT_TO_REAL(GVL_Param.N_PISOS - 1) * GVL_Param.ALTURA_PISO + 0.2)) THEN
	dwCond := dwCond OR 16#0080;                                              // b7 sobrerrecorrido
END_IF
GVL_HMI.dwAlarmasActivas := dwCond;
fbAlarmas(dwCondiciones := dwCond, xReconocer := GVL_HMI.xReconocer);
GVL_HMI.dwAlarmas := fbAlarmas.dwEnclavadas;
xFalloCritico := dwCond <> 0;

// ---- 4. Prioridades globales
IF xFalloCritico AND (eEstado <> E_Estado.MANTENIMIENTO) THEN
	eEstado := E_Estado.FALLO;
END_IF
IF GVL_HMI.xModoMantenimiento AND NOT xMantAnt
   AND ((eEstado = E_Estado.REPOSO) OR (eEstado = E_Estado.FALLO)) THEN
	eEstado := E_Estado.MANTENIMIENTO;
END_IF
xMantAnt := GVL_HMI.xModoMantenimiento;

// ---- 5. Máquina de estados
xPedirAbrir := FALSE; xPedirCerrar := FALSE; xPedirSubir := FALSE; xPedirBajar := FALSE;
GVL_HMI.xAvisoMarchaRechazada := FALSE;
CASE eEstado OF
E_Estado.INICIALIZACION:
	FOR i := 0 TO GVL_Param.N_PISOS - 1 DO GVL_HMI.aSolicitud[i] := FALSE; END_FOR
	GVL_HMI.iReintentosPuerta := 0;
	IF xDatoOK AND fbPuertas.xCerrada AND NOT xFalloCritico THEN
		eEstado := E_Estado.REPOSO;
	ELSIF xDatoOK AND NOT xFalloCritico AND xParado THEN
		xPedirCerrar := TRUE;   // cierre supervisado tras reinicio, sin marcha
	END_IF

E_Estado.REPOSO:
	IF GVL_HMI.aSolicitud[GVL_HMI.iPisoActual] THEN
		GVL_HMI.aSolicitud[GVL_HMI.iPisoActual] := FALSE;
		eEstado := E_Estado.APERTURA;
	ELSE
		iMejor := -1;
		FOR i := 0 TO GVL_Param.N_PISOS - 1 DO
			IF GVL_HMI.aSolicitud[i] AND ((iMejor < 0) OR (ABS(i - GVL_HMI.iPisoActual) < ABS(iMejor - GVL_HMI.iPisoActual))) THEN
				iMejor := i;
			END_IF
		END_FOR
		IF iMejor >= 0 THEN
			GVL_Ordenes.iPisoDestino := iMejor;
			eEstado := E_Estado.PREPARACION_VIAJE;
		END_IF
	END_IF

E_Estado.APERTURA:
	xPedirAbrir := TRUE;
	IF fbPuertas.xAbierta THEN eEstado := E_Estado.PUERTA_ABIERTA; END_IF

E_Estado.PUERTA_ABIERTA:
	IF GVL_HMI.aSolicitud[GVL_HMI.iPisoActual] THEN   // nueva llamada en el mismo piso: reinicia la espera
		GVL_HMI.aSolicitud[GVL_HMI.iPisoActual] := FALSE;
		tonEspera(IN := FALSE);
	END_IF
	tonEspera(IN := TRUE, PT := GVL_Param.T_ESPERA_ABIERTA);
	IF tonEspera.Q THEN
		tonEspera(IN := FALSE);
		eEstado := E_Estado.CIERRE;
	END_IF

E_Estado.CIERRE:
	IF GVL_Planta.xObstaculo THEN
		GVL_HMI.iReintentosPuerta := GVL_HMI.iReintentosPuerta + 1;
		eEstado := E_Estado.APERTURA;
	ELSE
		xPedirCerrar := TRUE;
		IF fbPuertas.xCerrada THEN
			GVL_HMI.iReintentosPuerta := 0;
			eEstado := E_Estado.REPOSO;
		END_IF
	END_IF

E_Estado.PREPARACION_VIAJE:
	IF NOT fbPuertas.xCerrada THEN
		GVL_HMI.xAvisoMarchaRechazada := TRUE;
		eEstado := E_Estado.CIERRE;
	ELSIF GVL_Planta.xCadenaSeguridad AND xDatoOK THEN
		eEstado := E_Estado.MARCHA;
	END_IF

E_Estado.MARCHA:
	rDestino := INT_TO_REAL(GVL_Ordenes.iPisoDestino) * GVL_Param.ALTURA_PISO;
	IF GVL_Planta.rPosCabina < rDestino - GVL_Param.TOL_NIVEL THEN
		xPedirSubir := TRUE;
	ELSIF GVL_Planta.rPosCabina > rDestino + GVL_Param.TOL_NIVEL THEN
		xPedirBajar := TRUE;
	ELSE
		eEstado := E_Estado.LLEGADA;
	END_IF
	// llegada por cruce (planta discreta): se detiene al alcanzar o pasar el destino
	IF (xSubirAnt AND GVL_Planta.rPosCabina >= rDestino - GVL_Param.TOL_NIVEL)
	   OR (xBajarAnt AND GVL_Planta.rPosCabina <= rDestino + GVL_Param.TOL_NIVEL) THEN
		xPedirSubir := FALSE; xPedirBajar := FALSE;
		eEstado := E_Estado.LLEGADA;
	END_IF

E_Estado.LLEGADA:
	GVL_HMI.aSolicitud[GVL_Ordenes.iPisoDestino] := FALSE;
	IF xParado AND GVL_Planta.xEnZonaPuerta AND NOT GVL_Planta.xConfKMSubir AND NOT GVL_Planta.xConfKMBajar THEN
		GVL_HMI.udiViajes := GVL_HMI.udiViajes + 1;
		eEstado := E_Estado.APERTURA;
	END_IF

E_Estado.FALLO:
	// todas las órdenes en FALSE (asignadas arriba). Salida solo con reconocimiento y sin causa.
	IF GVL_HMI.xReconocer AND NOT xFalloCritico THEN
		eEstado := E_Estado.INICIALIZACION;
	END_IF

E_Estado.MANTENIMIENTO:
	// inmovilización virtual: ninguna orden; las solicitudes se descartan
	FOR i := 0 TO GVL_Param.N_PISOS - 1 DO GVL_HMI.aSolicitud[i] := FALSE; END_FOR
	IF GVL_HMI.xFinMantenimiento THEN
		eEstado := E_Estado.INICIALIZACION;
	END_IF
END_CASE

// ---- 6. Enclavamientos (independientes de la máquina de estados)
xPermisoMarcha := (eEstado = E_Estado.MARCHA) AND fbPuertas.xCerrada AND GVL_Planta.xCadenaSeguridad
                  AND xDatoOK AND NOT xFalloCritico;
xPermisoApertura := xParado AND GVL_Planta.xEnZonaPuerta AND NOT xFalloCritico
                    AND NOT GVL_Planta.xConfKMSubir AND NOT GVL_Planta.xConfKMBajar;
fbTraccion(xPedirSubir := xPedirSubir, xPedirBajar := xPedirBajar, xPermiso := xPermisoMarcha,
           xConfKMSubir := GVL_Planta.xConfKMSubir, xConfKMBajar := GVL_Planta.xConfKMBajar,
           xReset := GVL_HMI.xReconocer, tConf := GVL_Param.T_CONF_KM);
fbPuertas(xPedirAbrir := xPedirAbrir AND NOT xFalloCritico, xPedirCerrar := xPedirCerrar AND NOT xFalloCritico,
          xPermisoApertura := xPermisoApertura,
          xFCAbierta := GVL_Planta.xPuertaAbiertaFC, xFCCerrada := GVL_Planta.xPuertaCerradaFC,
          xObstaculo := GVL_Planta.xObstaculo, xReset := GVL_HMI.xReconocer, tMax := GVL_Param.T_PUERTA_MAX);

GVL_Ordenes.xOrdenSubir  := fbTraccion.xSubir AND NOT xFalloCritico;
GVL_Ordenes.xOrdenBajar  := fbTraccion.xBajar AND NOT xFalloCritico;
GVL_Ordenes.xOrdenAbrir  := fbPuertas.xAbrir;
GVL_Ordenes.xOrdenCerrar := fbPuertas.xCerrar;
GVL_Ordenes.iEstado := eEstado;
xSubirAnt := GVL_Ordenes.xOrdenSubir;
xBajarAnt := GVL_Ordenes.xOrdenBajar;

// ---- 7. Monitor de invariantes (no actúa: registra violaciones para las pruebas)
IF ((GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar) AND NOT GVL_Planta.xPuertaCerradaFC)
   OR (GVL_Ordenes.xOrdenSubir AND GVL_Ordenes.xOrdenBajar)
   OR (GVL_Ordenes.xOrdenAbrir AND GVL_Ordenes.xOrdenCerrar)
   OR (GVL_Ordenes.xOrdenAbrir AND NOT xParado)
   OR ((eEstado = E_Estado.FALLO) AND (GVL_Ordenes.xOrdenSubir OR GVL_Ordenes.xOrdenBajar OR GVL_Ordenes.xOrdenAbrir OR GVL_Ordenes.xOrdenCerrar)) THEN
	GVL_HMI.xViolacionInvariante := TRUE;
END_IF

// ---- 8. Contadores de exposición
IF GVL_Planta.xConfKMSubir AND NOT xConfSAnt THEN GVL_HMI.udiManiobrasKM := GVL_HMI.udiManiobrasKM + 1; END_IF
IF GVL_Planta.xConfKMBajar AND NOT xConfBAnt THEN GVL_HMI.udiManiobrasKM := GVL_HMI.udiManiobrasKM + 1; END_IF
IF fbPuertas.xCerrada AND NOT xCerradaAnt THEN GVL_HMI.udiCiclosPuerta := GVL_HMI.udiCiclosPuerta + 1; END_IF
xConfSAnt := GVL_Planta.xConfKMSubir;
xConfBAnt := GVL_Planta.xConfKMBajar;
xCerradaAnt := fbPuertas.xCerrada;
