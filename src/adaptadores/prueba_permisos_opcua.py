"""B36 · Permisos del servidor OPC UA del PLC B25 (encargo D07).

Lee el nivel de acceso de cada variable publicada y prueba la escritura de las salidas del PLC escribiendo el MISMO
valor que acaba de leer, de modo que, si el servidor la aceptara por error, el estado del PLC no cambia.
Esperado: salidas del PLC (GVL_Ordenes, indicadores de GVL_HMI, GVL_FS.bSalidasFS) en solo lectura; entradas que
escriben la planta y los paneles de prueba en lectura y escritura.

Uso: py -m src.adaptadores.prueba_permisos_opcua      Salida: results/B36_permisos_opcua_<marca>.json
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
from pathlib import Path

from asyncua import Client, ua

from src.adaptadores.planta_tiempo_real import buscar

ESCRIBIBLES = {"GVL_Planta.*", "GVL_FS.iEntradasFS", "GVL_HMI.aSolicitud", "GVL_HMI.aLlamadaSubir",
               "GVL_HMI.aLlamadaBajar", "GVL_HMI.xBotonAbrir", "GVL_HMI.xBotonCerrar", "GVL_HMI.xReconocer",
               "GVL_HMI.xModoMantenimiento", "GVL_HMI.xFinMantenimiento", "GVL_HMI.xModoPrueba"}
PRUEBA_ESCRITURA = ["GVL_Ordenes.xOrdenSubir", "GVL_Ordenes.iEstado", "GVL_HMI.dwAlarmas", "GVL_HMI.udiViajes",
                    "GVL_HMI.sUsuarioActivo", "GVL_FS.bSalidasFS"]


def esperado_escribible(clave: str) -> bool:
    gvl = clave.split(".")[0]
    return clave in ESCRIBIBLES or f"{gvl}.*" in ESCRIBIBLES


async def main(url="opc.tcp://localhost:4840"):
    res = {"fecha": dt.datetime.now().isoformat(timespec="seconds"), "url": url, "variables": [], "escrituras": []}
    async with Client(url=url, timeout=10) as cli:
        app = await buscar(cli.nodes.objects, "Application")
        nodos = {}
        for gvl in ("GVL_Planta", "GVL_Ordenes", "GVL_HMI", "GVL_FS"):
            g = await buscar(app, gvl, prof=8)
            for h in await g.get_children():
                nodos[f"{gvl}.{(await h.read_browse_name()).Name}"] = h
        for k, h in sorted(nodos.items()):
            acc = (await h.read_attribute(ua.AttributeIds.UserAccessLevel)).Value.Value
            acc = acc if isinstance(acc, int) else sum(1 << int(a) for a in acc)   # byte o conjunto de bits
            escribe = bool(acc & 0x02)                                            # bit CurrentWrite
            res["variables"].append({"variable": k, "escribible": escribe, "esperado": esperado_escribible(k),
                                     "ok": escribe == esperado_escribible(k)})
        for k in PRUEBA_ESCRITURA:
            h = nodos[k]
            dv = await h.read_data_value()
            try:
                await h.write_value(ua.DataValue(dv.Value))
                res["escrituras"].append({"variable": k, "resultado": "aceptada", "ok": False})
            except Exception as e:
                res["escrituras"].append({"variable": k, "resultado": type(e).__name__, "ok": True})
    res["aprobado"] = all(v["ok"] for v in res["variables"]) and all(w["ok"] for w in res["escrituras"])
    res["resumen"] = {"variables": len(res["variables"]), "acceso_correcto": sum(v["ok"] for v in res["variables"]),
                      "escrituras_rechazadas": sum(w["ok"] for w in res["escrituras"]),
                      "escrituras_probadas": len(res["escrituras"])}
    out = Path("results") / f"B36_permisos_opcua_{dt.datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res["resumen"], ensure_ascii=False), "aprobado:", res["aprobado"])
    for v in res["variables"]:
        if not v["ok"]:
            print("  acceso distinto al esperado:", v["variable"], "escribible" if v["escribible"] else "solo lectura")
    print("Registro:", out.resolve())


if __name__ == "__main__":
    asyncio.run(main())
