# Estado del trabajo — 2026-12-03 21:30 (antes de reiniciar el equipo)

## Dónde está cada cosa
* `Documentos\TESIS\` — copia completa del repositorio (código, configuración, documentación, resultados B21, B22, B24, proyectos CODESYS).
* `Documentos\TESIS\trabajo_original_CosimulacionAscensor\` — copia de la carpeta de trabajo de la sesión (`Documentos\CosimulacionAscensor`): proyectos CODESYS con sus archivos auxiliares (.opt, bootinfo, compileinfo, archivo de símbolos .xml) y registros de la prueba B21.
* GitHub: `juditharias-sh/CosimulacionAsensor`, rama `desarrollo` (último commit del Bloque 2.4).
* `Documentos\TESIS\data\originales\Lenze-GD.zip.part` — descarga de Lenze-GD en curso (≈ 3,0 de 4,2 GB). Es reanudable: tras reiniciar, doble clic en `TESIS\descargar_lenze.bat` y continúa desde donde quedó.

## Bloques
| Bloque | Estado |
|---|---|
| Etapa 1 / OE1 matriz | Cerrado |
| 2.1 Conectividad | Python ⇄ CODESYS por OPC UA verificado (6/6, runtime 3.5.15.40; repetir en 3.5.9.10). **FluidSIM ⇄ CODESYS por OPC DA verificado** (B21b) y **lazo completo de las tres aplicaciones aprobado** (B21c, 2026-12-04 00:09, 10/10, 110–326 ms). Procedimiento de arranque en `docs/pruebas/B21c_lazo_tres_apps.md` |
| 2.2 Modelo de planta | Cerrado, pendiente supervisión |
| 2.3 Lógica PLC (B23) | 8/8 pruebas en simulación, pendiente supervisión |
| 2.4 Núcleo predictivo | Cerrado, pendiente supervisión (`results\B24_nucleo_predictivo_20261203_183122\LEEME.md`) |

## Reintento OPC DA con FluidSIM (en curso al reiniciar)
1. OPC Configurator (`C:\ProgramData\CoDeSysOPC\OPCServer.ini`): conexión `PLC_GW3`, TCP/IP directo a 127.0.0.1:11740, gateway localhost:1217. Revisada, correcta, sin cambios.
2. Al iniciar sesión desde CODESYS: "Conexión con la puerta de enlace cerrada"; el escaneo de red se queda en "Buscar…". El PLC (runtime) no estaba en marcha.
3. Siguiente paso tras reiniciar: Start PLC desde el ícono de la bandeja → iniciar sesión en `B21_conectividad.project` (GVL_IO + Symbol configuration) → descargar → Run → en FluidSIM agregar el módulo OPC y vincular cada variable de GVL_IO → play.
4. Riesgo conocido: en el intento anterior el servidor OPC DA no arrancó por licencia (CodeMeter 101597:8772).

## Pendientes siguientes
Integración B23 ⇄ planta Python por OPC UA; Etapa 3 (HMI dual); Etapa 4 (políticas y Monte Carlo pareado 5/10 años).
