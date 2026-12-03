// Enclavamiento de alarmas. Reconocer solo borra las que ya no están presentes.
FUNCTION_BLOCK FB_Alarmas
VAR_INPUT
	dwCondiciones : DWORD;
	xReconocer    : BOOL;
END_VAR
VAR_OUTPUT
	dwEnclavadas : DWORD;
	xHayAlarma   : BOOL;
END_VAR
// ---- cuerpo
dwEnclavadas := dwEnclavadas OR dwCondiciones;
IF xReconocer THEN
	dwEnclavadas := dwCondiciones;
END_IF
xHayAlarma := dwEnclavadas <> 0;
