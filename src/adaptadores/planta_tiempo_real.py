"""Bloque 2.5 — planta del ascensor en tiempo real acoplada al PLC (OPC UA) y a FluidSIM (vía PLC).

Cadena de integración:
  PLC (B25) --GVL_Ordenes--> [este adaptador: cabina + puertas] --GVL_Planta--> PLC
  PLC --GVL_FS.bSalidasFS--> FluidSIM (bobinas K1/K2) --contactos auxiliares, cadena--> GVL_FS.iEntradasFS --> PLC
La cabina solo se mueve si el contactor de su sentido está CONFIRMADO por FluidSIM
(GVL_Planta.xConfKMSubir / xConfKMBajar, que el PLC copia desde GVL_FS).

Dueños de cada señal (D-03): este adaptador escribe SOLO GVL_Planta (posición, velocidad, zona, finales de
carrera de puerta, obstáculo, lote) y, como sustituto de la botonera, GVL_HMI.aSolicitud. No escribe órdenes,
ni confirmaciones de contactores, ni la cadena de seguridad (son del PLC y de FluidSIM).

Física reducida en tiempo real (paso 50 ms), coherente con config/parametros_caso.yaml:
  * accionamiento: lleva la cabina al piso destino con aceleración a_max, velocidad v_max y frenado
    v <= sqrt(2·a·d); velocidad mínima de nivelación 0.05 m/s; freno inmediato si cae el contactor.
  * puertas: apertura en tiempo_apertura, cierre en tiempo_cierre; finales de carrera a 1 % y 99 %.

Uso:
  py planta_tiempo_real.py --viajes 3,0,5,2 --salida ..\\..\\results
Salida: results/B25_<marca>/{eventos.jsonl, traza.csv, manifiesto.json}
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import json
import math
import platform
import sys
import time
from pathlib import Path

from asyncua import Client, ua

GVLS = {
    "GVL_Planta": ["udiIdLote", "rPosCabina", "rVelCabina", "xEnZonaPuerta", "xPuertaAbiertaFC",
                   "xPuertaCerradaFC", "xObstaculo", "xConfKMSubir", "xConfKMBajar", "xCadenaSeguridad"],
    "GVL_Ordenes": ["xOrdenSubir", "xOrdenBajar", "xOrdenAbrir", "xOrdenCerrar", "iPisoDestino", "iEstado",
                    "udiIdLoteEco", "udiLatido"],
    "GVL_HMI": ["aSolicitud", "dwAlarmas", "dwAlarmasActivas", "iPisoActual", "udiViajes", "udiCiclosPuerta",
                "udiManiobrasKM", "xViolacionInvariante", "xModoPrueba", "xReconocer"],
    "GVL_FS": ["bSalidasFS", "iEntradasFS"],
}
ESTADOS = ["INICIALIZACION", "REPOSO", "APERTURA", "PUERTA_ABIERTA", "CIERRE", "PREPARACION_VIAJE",
           "MARCHA", "LLEGADA", "FALLO", "MANTENIMIENTO"]

# Parámetros (config/parametros_caso.yaml, sección cinemática y puertas)
ALTURA = 2.7
V_MAX, A_MAX, V_NIVEL = 1.0, 0.8, 0.05
T_ABRIR, T_CERRAR = 2.5, 3.0
DT = 0.05


async def buscar(nodo, nombre, prof=0):
    if prof > 10:
        return None
    for h in await nodo.get_children():
        if (await h.read_browse_name()).Name == nombre:
            return h
        r = await buscar(h, nombre, prof + 1)
        if r is not None:
            return r
    return None


async def descubrir(cli):
    nodos, tipos = {}, {}
    app = await buscar(cli.nodes.objects, "Application")
    if app is None:
        raise RuntimeError("No se encontró Application: revisar Symbol configuration del proyecto B25")
    for gvl, vars_ in GVLS.items():
        g = await buscar(app, gvl, prof=8)
        if g is None:
            raise RuntimeError(f"No se encontró {gvl} en el servidor OPC UA")
        for h in await g.get_children():
            n = (await h.read_browse_name()).Name
            if n in vars_:
                nodos[f"{gvl}.{n}"] = h
                tipos[f"{gvl}.{n}"] = await h.read_data_type_as_variant_type()
    faltan = [f"{g}.{v}" for g, vs in GVLS.items() for v in vs if f"{g}.{v}" not in nodos]
    if faltan:
        raise RuntimeError(f"Variables no publicadas: {faltan}")
    return nodos, tipos


class Planta:
    def __init__(self, piso0=0):
        self.x = piso0 * ALTURA
        self.v = 0.0
        self.puerta = 0.0      # 0 cerrada, 1 abierta
        self.obstaculo = False

    def paso(self, o):
        # --- tracción: solo con contactor confirmado por FluidSIM en el sentido pedido
        destino = o["GVL_Ordenes.iPisoDestino"] * ALTURA
        sube = o["GVL_Planta.xConfKMSubir"] and o["GVL_Ordenes.xOrdenSubir"]
        baja = o["GVL_Planta.xConfKMBajar"] and o["GVL_Ordenes.xOrdenBajar"]
        if sube or baja:
            d = destino - self.x
            sentido = 1.0 if sube else -1.0
            # perfil de frenado con 80 % de la deceleración disponible (margen para el paso discreto)
            v_obj = sentido * max(V_NIVEL, min(V_MAX, math.sqrt(2 * 0.8 * A_MAX * max(abs(d) - 0.002, 0.0))))
            dv = max(-A_MAX * DT, min(A_MAX * DT, v_obj - self.v))
            self.v += dv
            if sentido * (d - self.v * DT) <= 0.0:   # nivelación: el accionamiento se detiene en el piso
                self.x, self.v = destino, 0.0
                return self._puertas(o)
        else:
            self.v = 0.0       # freno mecánico al caer el contactor
        self.x += self.v * DT
        self._puertas(o)

    def _puertas(self, o):
        if o["GVL_Ordenes.xOrdenAbrir"] and not o["GVL_Ordenes.xOrdenCerrar"]:
            self.puerta = min(1.0, self.puerta + DT / T_ABRIR)
        elif o["GVL_Ordenes.xOrdenCerrar"] and not self.obstaculo:
            self.puerta = max(0.0, self.puerta - DT / T_CERRAR)

    def salidas(self, lote):
        piso_cercano = round(self.x / ALTURA)
        return {
            "GVL_Planta.udiIdLote": lote,
            "GVL_Planta.rPosCabina": self.x,
            "GVL_Planta.rVelCabina": self.v,
            "GVL_Planta.xEnZonaPuerta": abs(self.x - piso_cercano * ALTURA) < 0.05,
            "GVL_Planta.xPuertaAbiertaFC": self.puerta >= 0.99,
            "GVL_Planta.xPuertaCerradaFC": self.puerta <= 0.01,
            "GVL_Planta.xObstaculo": self.obstaculo,
        }


async def ciclo(args):
    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = Path(args.salida) / f"B25_integracion_{marca}"
    carpeta.mkdir(parents=True, exist_ok=True)
    fev = (carpeta / "eventos.jsonl").open("w", encoding="utf-8")

    def log(ev, **d):
        lin = {"t": round(time.monotonic() - t0, 3), "evento": ev, **d}
        fev.write(json.dumps(lin, ensure_ascii=False, default=str) + "\n")
        fev.flush()
        print(f"{lin['t']:8.2f}s  {ev}: {d}")

    t0 = time.monotonic()
    viajes = [int(p) for p in args.viajes.split(",")]
    manif = {"run_id": f"B25_integracion_{marca}", "etiqueta_evidencia": "salida de cosimulación integrada",
             "url": args.url, "viajes_pedidos": viajes, "dt_s": DT, "python": sys.version,
             "so": platform.platform(), "parametros": {"v_max": V_MAX, "a_max": A_MAX, "altura_piso": ALTURA,
                                                      "t_abrir": T_ABRIR, "t_cerrar": T_CERRAR}}
    async with Client(url=args.url, timeout=10) as cli:
        nodos, tipos = await descubrir(cli)
        log("descubrimiento", n_nodos=len(nodos))
        lectura = [k for k in nodos if not k.startswith("GVL_HMI.aSolicitud")]
        n_ciclo, recon_fin, n_recon = 0, None, 0
        planta, lote = Planta(), 0
        traza = (carpeta / "traza.csv").open("w", newline="", encoding="utf-8")
        w = csv.writer(traza)
        w.writerow(["t", "x", "v", "puerta", "estado", "orden_sub", "orden_baj", "conf_sub", "conf_baj",
                    "cadena", "orden_abr", "orden_cer", "destino", "alarmas", "bSalidasFS", "iEntradasFS"])
        pendientes = list(viajes)
        solicitado = None
        estado_ant, conf_ant, orden_ant = None, (False, False), (False, False)
        t_orden = {}
        latencias = []
        llegadas = []
        t_fin = time.monotonic() + args.tiempo_max
        while time.monotonic() < t_fin:
            ti = time.monotonic()
            vals = await cli.read_values([nodos[k] for k in lectura])
            o = dict(zip(lectura, vals))
            planta.paso(o)
            lote = (lote + 1) % 4_000_000_000
            out = planta.salidas(lote)
            await cli.write_values([nodos[k] for k in out],
                                   [ua.DataValue(ua.Variant(v, tipos[k])) for k, v in out.items()])
            est = int(o["GVL_Ordenes.iEstado"])
            n_ciclo += 1
            # --- arranque: sin datos de planta el PLC entra (correctamente) en FALLO; tras 1 s de datos
            #     válidos se pulsa Reconocer, como haría el operador desde la HMI técnica
            if est == 8 and n_ciclo > 20 and recon_fin is None and n_recon < 3 and not llegadas:
                await nodos["GVL_HMI.xReconocer"].write_value(ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))
                recon_fin, n_recon = n_ciclo + 6, n_recon + 1
                log("reconocer_arranque", alarmas=int(o["GVL_HMI.dwAlarmas"]), activas=int(o["GVL_HMI.dwAlarmasActivas"]))
            if recon_fin is not None and n_ciclo >= recon_fin:
                await nodos["GVL_HMI.xReconocer"].write_value(ua.DataValue(ua.Variant(False, ua.VariantType.Boolean)))
                recon_fin = None
            # --- latencia orden -> confirmación del contactor (pasa por FluidSIM)
            orden = (o["GVL_Ordenes.xOrdenSubir"], o["GVL_Ordenes.xOrdenBajar"])
            conf = (o["GVL_Planta.xConfKMSubir"], o["GVL_Planta.xConfKMBajar"])
            for i, nombre in enumerate(("K1_subir", "K2_bajar")):
                if orden[i] and not orden_ant[i]:
                    t_orden[nombre] = ti
                if conf[i] and not conf_ant[i] and nombre in t_orden:
                    lat = (ti - t_orden.pop(nombre)) * 1000
                    latencias.append(lat)
                    log("confirmacion_contactor", contactor=nombre, latencia_ms=round(lat, 1))
            orden_ant, conf_ant = orden, conf
            if est != estado_ant:
                log("estado", estado=ESTADOS[est] if 0 <= est < 10 else est, x=round(planta.x, 4),
                    alarmas=int(o["GVL_HMI.dwAlarmas"]))
                if est == 3 and solicitado is not None:      # PUERTA_ABIERTA en el piso pedido
                    err = planta.x - solicitado * ALTURA
                    llegadas.append({"piso": solicitado, "error_nivel_mm": round(err * 1000, 1),
                                     "t_s": round(ti - t0, 2)})
                    log("llegada", piso=solicitado, error_nivel_mm=round(err * 1000, 1))
                    solicitado = None
                estado_ant = est
            # --- botonera: siguiente llamada cuando el PLC está en reposo
            if est == 1 and solicitado is None:
                if not pendientes:
                    log("fin_secuencia")
                    break
                solicitado = pendientes.pop(0)
                await nodos["GVL_HMI.aSolicitud"].write_value(
                    ua.DataValue(ua.Variant([i == solicitado for i in range(6)], ua.VariantType.Boolean)))
                log("llamada", piso=solicitado)
            if est == 8 and estado_ant == 8 and n_ciclo % 20 == 0 and (llegadas or n_recon >= 3):
                log("fallo_plc", alarmas=int(o["GVL_HMI.dwAlarmas"]),
                    activas=int(o["GVL_HMI.dwAlarmasActivas"]))
                if args.parar_en_fallo:
                    break
            w.writerow([round(ti - t0, 3), round(planta.x, 4), round(planta.v, 4), round(planta.puerta, 3), est,
                        int(orden[0]), int(orden[1]), int(conf[0]), int(conf[1]),
                        int(o["GVL_Planta.xCadenaSeguridad"]), int(o["GVL_Ordenes.xOrdenAbrir"]),
                        int(o["GVL_Ordenes.xOrdenCerrar"]), int(o["GVL_Ordenes.iPisoDestino"]),
                        int(o["GVL_HMI.dwAlarmas"]), int(o["GVL_FS.bSalidasFS"]), int(o["GVL_FS.iEntradasFS"])])
            await asyncio.sleep(max(0.0, DT - (time.monotonic() - ti)))
        traza.close()
        final = dict(zip(lectura, await cli.read_values([nodos[k] for k in lectura])))
    resumen = {"viajes_pedidos": viajes, "llegadas": llegadas,
               "viajes_completos": len(llegadas), "aprobado": len(llegadas) == len(viajes) and
               not final["GVL_HMI.xViolacionInvariante"] and int(final["GVL_HMI.dwAlarmas"]) == 0,
               "latencia_contactor_ms": {"n": len(latencias), "min": round(min(latencias), 1) if latencias else None,
                                         "max": round(max(latencias), 1) if latencias else None,
                                         "media": round(sum(latencias) / len(latencias), 1) if latencias else None},
               "violacion_invariante": bool(final["GVL_HMI.xViolacionInvariante"]),
               "alarmas_final": int(final["GVL_HMI.dwAlarmas"]),
               "contadores_plc": {k.split(".")[1]: int(final[k]) for k in
                                  ("GVL_HMI.udiViajes", "GVL_HMI.udiCiclosPuerta", "GVL_HMI.udiManiobrasKM")}}
    log("resumen", **resumen)
    manif["resumen"] = resumen
    (carpeta / "manifiesto.json").write_text(json.dumps(manif, indent=2, ensure_ascii=False, default=str),
                                             encoding="utf-8")
    fev.close()
    print(f"\nRegistro guardado en: {carpeta.resolve()}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="opc.tcp://localhost:4840")
    p.add_argument("--viajes", default="3,0,5,2")
    p.add_argument("--tiempo-max", type=float, default=240.0)
    p.add_argument("--salida", default="results")
    p.add_argument("--parar-en-fallo", action="store_true")
    asyncio.run(ciclo(p.parse_args()))
