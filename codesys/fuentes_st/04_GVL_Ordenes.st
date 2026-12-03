// Salidas del PLC. Consumidores: FluidSIM (contactores) y Python (planta), HMI.
{attribute 'qualified_only'}
VAR_GLOBAL
	xOrdenSubir  : BOOL;
	xOrdenBajar  : BOOL;
	xOrdenAbrir  : BOOL;
	xOrdenCerrar : BOOL;
	iPisoDestino : INT;
	iEstado      : INT;     // E_Estado como entero para OPC/HMI
	udiIdLoteEco : UDINT;
	udiLatido    : UDINT;
END_VAR
