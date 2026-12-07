// DUT: estados del coordinador (rango 0..9 = plc.estado en config/contrato_senales.yaml)
TYPE E_Estado :
(
	INICIALIZACION := 0,
	REPOSO := 1,
	APERTURA := 2,
	PUERTA_ABIERTA := 3,
	CIERRE := 4,
	PREPARACION_VIAJE := 5,
	MARCHA := 6,
	LLEGADA := 7,
	FALLO := 8,
	MANTENIMIENTO := 9
) INT;
END_TYPE
