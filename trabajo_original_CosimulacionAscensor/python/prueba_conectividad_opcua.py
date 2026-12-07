"""Bloque 2.1 - Prueba mínima de conectividad Python <-> CODESYS (OPC UA).

Recorrido que se registra (guía técnica §4.2):
  Python escribe GVL_IO.xCmdPython -> PLC activa bSalidasFS.0 -> FluidSIM energiza K1
  -> contacto auxiliar de K1 llega a bEntradasFS.0 -> PLC incrementa diContador -> Python lo lee.

Fases:
  1. Descubrimiento: recorre el espacio de direcciones y localiza los nodos de GVL_IO
     por su BrowseName (los NodeId no se inventan, se obtienen de la instalación).
  2. Lectura inicial: valor, tipo y calidad (StatusCode) de cada variable.
  3. Eco: escribe xCmdPython=TRUE, espera el flanco en diContador, mide la latencia,
     y repite con FALSE.
  4. Pérdida de enlace: supervisa udiLatido; si deja de cambiar más de
     --caducidad segundos o la sesión cae, lo marca como dato caducado y reintenta
     la conexión. El operador detiene el PLC o FluidSIM a mano durante esta fase.

Etiqueta de evidencia: salida de cosimulación integrada (prueba real entre programas).

Uso:
  py -m pip install asyncua
  py prueba_conectividad_opcua.py --url opc.tcp://localhost:4840 --duracion-perdida 90
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import platform
import sys
import time
from pathlib import Path

from asyncua import Client, ua

VARIABLES = ["bEntradasFS", "bSalidasFS", "xCmdPython", "xConfK1", "diContador", "udiLatido"]


class Registro:
    """Escribe un evento por línea (JSON Lines) con marca de tiempo y secuencia."""

    def __init__(self, carpeta: Path):
        carpeta.mkdir(parents=True, exist_ok=True)
        self.ruta = carpeta / "eventos.jsonl"
        self._f = self.ruta.open("a", encoding="utf-8")
        self.seq = 0

    def __call__(self, evento: str, **datos):
        self.seq += 1
        linea = {
            "seq": self.seq,
            "t_recepcion": dt.datetime.now().isoformat(timespec="milliseconds"),
            "t_mono_s": round(time.monotonic(), 4),
            "evento": evento,
            **datos,
        }
        self._f.write(json.dumps(linea, ensure_ascii=False, default=str) + "\n")
        self._f.flush()
        print(f"[{linea['seq']:04d}] {evento}: {datos}")

    def cerrar(self):
        self._f.close()


async def buscar_nodo(nodo, nombre: str, profundidad: int = 0, max_prof: int = 10):
    """Búsqueda en profundidad del primer nodo cuyo BrowseName.Name == nombre."""
    if profundidad > max_prof:
        return None
    for hijo in await nodo.get_children():
        bn = await hijo.read_browse_name()
        if bn.Name == nombre:
            return hijo
        encontrado = await buscar_nodo(hijo, nombre, profundidad + 1, max_prof)
        if encontrado is not None:
            return encontrado
    return None


async def descubrir(cliente: Client, log: Registro) -> dict:
    objetos = cliente.nodes.objects
    gvl = await buscar_nodo(objetos, "GVL_IO")
    if gvl is None:
        raise RuntimeError("No se encontró GVL_IO: revisar Symbol configuration y descarga al PLC")
    nodos = {}
    for hijo in await gvl.get_children():
        nombre = (await hijo.read_browse_name()).Name
        if nombre in VARIABLES:
            nodos[nombre] = hijo
    faltan = sorted(set(VARIABLES) - set(nodos))
    log("descubrimiento", gvl_nodeid=gvl.nodeid.to_string(),
        nodos={k: v.nodeid.to_string() for k, v in nodos.items()}, faltan=faltan)
    if faltan:
        raise RuntimeError(f"Variables no publicadas: {faltan}")
    return nodos


async def leer(nodo):
    dv = await nodo.read_data_value()
    return {
        "valor": dv.Value.Value,
        "tipo": dv.Value.VariantType.name,
        "calidad": dv.StatusCode.name,
        "t_fuente": dv.SourceTimestamp,
        "t_servidor": dv.ServerTimestamp,
    }


async def escribir_bool(nodo, valor: bool):
    await nodo.write_value(ua.DataValue(ua.Variant(valor, ua.VariantType.Boolean)))


async def fase_eco(nodos: dict, log: Registro, timeout_s: float, repeticiones: int,
                   sin_fluidsim: bool = False):
    """Con sin_fluidsim=True la confirmación es el bit de salida del PLC (eco Python->PLC->Python),
    porque el lazo por el relé K1 de FluidSIM está en espera de licencia."""
    resultados = []
    for i in range(repeticiones):
        for valor in (True, False):
            antes = (await leer(nodos["diContador"]))["valor"]
            t0 = time.monotonic()
            await escribir_bool(nodos["xCmdPython"], valor)
            log("comando_escrito", repeticion=i, xCmdPython=valor, diContador_antes=antes)
            ok = False
            while time.monotonic() - t0 < timeout_s:
                if sin_fluidsim:
                    conf = bool(int((await leer(nodos["bSalidasFS"]))["valor"]) & 1)
                else:
                    conf = (await leer(nodos["xConfK1"]))["valor"]
                if conf == valor:
                    ok = True
                    break
                await asyncio.sleep(0.01)
            latencia_ms = round((time.monotonic() - t0) * 1000, 1)
            despues = await leer(nodos["diContador"])
            salida = (await leer(nodos["bSalidasFS"]))["valor"]
            entrada = (await leer(nodos["bEntradasFS"]))["valor"]
            esperado = antes + 1 if (valor and not sin_fluidsim) else antes
            r = {
                "repeticion": i, "xCmdPython": valor, "confirmado": ok,
                "latencia_ms": latencia_ms, "bSalidasFS": salida, "bEntradasFS": entrada,
                "diContador": despues["valor"], "diContador_esperado": esperado,
                "contador_correcto": despues["valor"] == esperado,
                "calidad": despues["calidad"], "modo": "sin_fluidsim" if sin_fluidsim else "lazo_K1",
            }
            log("eco_resultado", **r)
            resultados.append(r)
            await asyncio.sleep(0.5)
    return resultados


async def fase_perdida(url: str, log: Registro, duracion_s: float, caducidad_s: float, periodo_s: float):
    """Supervisa el latido; el operador interrumpe el PLC o el enlace durante esta fase."""
    log("perdida_inicio", duracion_s=duracion_s, caducidad_s=caducidad_s,
        instruccion="Detener el PLC (o FluidSIM) unos segundos y volver a iniciarlo")
    t_fin = time.monotonic() + duracion_s
    estado = "sin_conexion"
    ultimo_latido, t_ultimo_cambio = None, time.monotonic()
    cliente = None
    while time.monotonic() < t_fin:
        try:
            if cliente is None:
                cliente = Client(url, timeout=2)
                await cliente.connect()
                nodos = await descubrir(cliente, log)
                log("reconexion_ok")
                ultimo_latido, t_ultimo_cambio = None, time.monotonic()
            lat = await leer(nodos["udiLatido"])
            if lat["valor"] != ultimo_latido:
                ultimo_latido, t_ultimo_cambio = lat["valor"], time.monotonic()
            congelado = time.monotonic() - t_ultimo_cambio > caducidad_s
            nuevo = "caducado" if congelado or lat["calidad"] != "Good" else "valido"
            if nuevo != estado:
                log("cambio_calidad", de=estado, a=nuevo, udiLatido=lat["valor"],
                    calidad_opc=lat["calidad"],
                    s_sin_cambio=round(time.monotonic() - t_ultimo_cambio, 2))
                estado = nuevo
        except Exception as exc:  # pérdida de sesión, servidor caído, timeout
            if estado != "sin_conexion":
                log("cambio_calidad", de=estado, a="sin_conexion", error=repr(exc))
                estado = "sin_conexion"
            if cliente is not None:
                try:
                    await cliente.disconnect()
                except Exception:
                    pass
                cliente = None
            await asyncio.sleep(1.0)
            continue
        await asyncio.sleep(periodo_s)
    if cliente is not None:
        await cliente.disconnect()
    log("perdida_fin", estado_final=estado)


async def principal(args):
    run_id = dt.datetime.now().strftime("B21_%Y%m%d_%H%M%S")
    carpeta = Path(args.salida) / run_id
    log = Registro(carpeta)
    manifiesto = {
        "run_id": run_id, "objetivo": "Bloque 2.1 - conectividad Python-CODESYS-FluidSIM",
        "etiqueta_evidencia": "salida de cosimulación integrada",
        "url": args.url, "python": sys.version, "so": platform.platform(),
        "asyncua": __import__("asyncua").__version__ if hasattr(__import__("asyncua"), "__version__") else "?",
        "parametros": vars(args),
    }
    (carpeta / "manifiesto.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False), encoding="utf-8")
    log("inicio", **manifiesto)

    async with Client(args.url, timeout=4) as cliente:
        nodos = await descubrir(cliente, log)
        for nombre, nodo in nodos.items():
            log("lectura_inicial", variable=nombre, **(await leer(nodo)))
        eco = await fase_eco(nodos, log, args.timeout_eco, args.repeticiones, args.sin_fluidsim)
        await escribir_bool(nodos["xCmdPython"], False)

    aprobado_eco = all(r["confirmado"] and r["contador_correcto"] for r in eco)
    log("eco_resumen", aprobado=aprobado_eco,
        latencia_ms_max=max(r["latencia_ms"] for r in eco),
        latencia_ms_min=min(r["latencia_ms"] for r in eco))

    if args.duracion_perdida > 0:
        await fase_perdida(args.url, log, args.duracion_perdida, args.caducidad, args.periodo)
    log("fin")
    log.cerrar()
    print(f"\nRegistro guardado en: {carpeta.resolve()}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="opc.tcp://localhost:4840")
    p.add_argument("--salida", default="results")
    p.add_argument("--repeticiones", type=int, default=3)
    p.add_argument("--timeout-eco", type=float, default=3.0)
    p.add_argument("--duracion-perdida", type=float, default=90.0)
    p.add_argument("--caducidad", type=float, default=1.0, help="s sin cambio de udiLatido = dato caducado")
    p.add_argument("--periodo", type=float, default=0.1)
    p.add_argument("--sin-fluidsim", action="store_true",
                   help="Eco solo Python-PLC (confirmación = bit de salida), sin el relé K1 de FluidSIM")
    asyncio.run(principal(p.parse_args()))
