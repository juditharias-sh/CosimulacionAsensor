// Órdenes de marcha con permiso, exclusión de sentidos y supervisión de contactores.
FUNCTION_BLOCK FB_Traccion
VAR_INPUT
	xPedirSubir  : BOOL;
	xPedirBajar  : BOOL;
	xPermiso     : BOOL;
	xConfKMSubir : BOOL;
	xConfKMBajar : BOOL;
	xReset       : BOOL;
	tConf        : TIME;
END_VAR
VAR_OUTPUT
	xSubir    : BOOL;
	xBajar    : BOOL;
	xFalloConf: BOOL;
END_VAR
VAR
	tonConf : TON;
	xDiscrepancia : BOOL;
END_VAR
// ---- cuerpo
xSubir := xPermiso AND xPedirSubir AND NOT xPedirBajar AND NOT xFalloConf;
xBajar := xPermiso AND xPedirBajar AND NOT xPedirSubir AND NOT xFalloConf;
// orden sin confirmación (actuador no responde) o confirmación sin orden (contacto pegado)
xDiscrepancia := (xSubir XOR xConfKMSubir) OR (xBajar XOR xConfKMBajar) OR (xConfKMSubir AND xConfKMBajar);
tonConf(IN := xDiscrepancia, PT := tConf);
IF tonConf.Q THEN
	xFalloConf := TRUE;
	xSubir := FALSE;
	xBajar := FALSE;
END_IF
IF xReset AND NOT xDiscrepancia THEN
	xFalloConf := FALSE;
END_IF
