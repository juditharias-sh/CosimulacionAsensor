// Ejecución de órdenes de puerta con permisos, supervisión de tiempo y conflicto de finales.
FUNCTION_BLOCK FB_Puertas
VAR_INPUT
	xPedirAbrir      : BOOL;
	xPedirCerrar     : BOOL;
	xPermisoApertura : BOOL;  // cabina parada en zona de puerta
	xFCAbierta       : BOOL;
	xFCCerrada       : BOOL;
	xObstaculo       : BOOL;
	xReset           : BOOL;
	tMax             : TIME;
END_VAR
VAR_OUTPUT
	xAbrir          : BOOL;
	xCerrar         : BOOL;
	xAbierta        : BOOL;
	xCerrada        : BOOL;
	xFalloTiempo    : BOOL;
	xFalloConflicto : BOOL;
END_VAR
VAR
	tonAbrir  : TON;
	tonCerrar : TON;
END_VAR
// ---- cuerpo
xFalloConflicto := xFCAbierta AND xFCCerrada;
xAbierta := xFCAbierta AND NOT xFCCerrada;
xCerrada := xFCCerrada AND NOT xFCAbierta;
IF xReset THEN
	xFalloTiempo := FALSE;
END_IF
// abrir tiene prioridad; nunca ambas órdenes a la vez
xAbrir  := xPedirAbrir AND xPermisoApertura AND NOT xAbierta
           AND NOT xFalloConflicto AND NOT xFalloTiempo;
xCerrar := xPedirCerrar AND NOT xAbrir AND NOT xCerrada AND NOT xObstaculo
           AND NOT xFalloConflicto AND NOT xFalloTiempo;
tonAbrir(IN := xAbrir, PT := tMax);
tonCerrar(IN := xCerrar, PT := tMax);
IF tonAbrir.Q OR tonCerrar.Q THEN
	xFalloTiempo := TRUE;
END_IF
