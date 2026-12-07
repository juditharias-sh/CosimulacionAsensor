// Validez del dato de planta: caducidad si el identificador de lote no cambia.
FUNCTION_BLOCK FB_Adquisicion
VAR_INPUT
	udiIdLote  : UDINT;
	tCaducidad : TIME;
	xHabilitar : BOOL;
END_VAR
VAR_OUTPUT
	xDatoValido : BOOL;
END_VAR
VAR
	udiAnterior  : UDINT;
	tonCaducidad : TON;
END_VAR
// ---- cuerpo
tonCaducidad(IN := xHabilitar AND (udiIdLote = udiAnterior), PT := tCaducidad);
xDatoValido := xHabilitar AND NOT tonCaducidad.Q;
udiAnterior := udiIdLote;
