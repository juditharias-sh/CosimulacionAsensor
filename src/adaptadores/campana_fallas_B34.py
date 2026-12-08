"""B34 — campaña de fallas con el proyecto final B25 (encargo del tutor, D02).

Ejecuta, contra el PLC real de CODESYS (proyecto B25, sin modo de prueba), una planta reducida en Python que
emula además los contactos auxiliares K1/K2 y la cadena de seguridad (decisión D-19), e inyecta fallas una por
una. Todo queda en una sola traza: entradas a la planta, órdenes del PLC, estado, alarmas, latido y eco del lote.

Escenarios
  E0  viaje normal de referencia (piso 0 -> 2)
  E1  solicitudes simultáneas arriba y abajo: el PLC debe elegir un destino y nunca dar SUBIR y BAJAR a la vez
  E2  confirmación invertida: en marcha de subida se confirma K2 (bajar) en lugar de K1
  E3  ambas confirmaciones a la vez durante la marcha
  E4  caída del final de puerta cerrada durante la marcha (la puerta sigue físicamente cerrada)
  E5  sobrerrecorrido R-12: con la cabina en reposo, la posición informada pasa 0,3 m del último piso
  E6  congelación de la tarea del PLC con OPC conectado: el operador pulsa Stop en CODESYS cuando se indica;
      la planta debe detectar latido y eco detenidos y frenar; tras Start, sin marcha hasta nueva solicitud
Cada escenario: preparar (reposo en un piso) -> inyectar -> observar 4 s -> retirar -> reconocer -> verificar
recuperación. No se modifica el PLC.

Uso (en el equipo con CODESYS en ejecución):
  py -m src.adaptadores.campana_fallas_B34 --escenarios E0,E1,E2,E3,E4,E5,E6
Salida: results/B34_campana_fallas_<marca>/{traza.csv, eventos.jsonl, resumen.json}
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

from src.adaptadores.planta_tiempo_real import ALTURA, A_MAX, DT, ESTADOS, T_ABRIR, T_CERRAR, V_MAX, V_NIVEL, buscar

GVLS = {
    "GVL_Planta": ["udiIdLote", "rPosCabina", "rVelCabina", "xEnZonaPuerta", "xPuertaAbiertaFC",
                   "xPuertaCerradaFC", "xObstaculo", "xConfKMSubir", "xConfKMBajar", "xCadenaSeguridad"],
    "GVL_Ordenes": ["xOrdenSubir", "xOrdenBajar", "xOrdenAbrir", "xOrdenCerrar", "iPisoDestino", "iEstado",
                    "udiIdLoteEco", "udiLatido"],
    "GVL_HMI": ["aSolicitud", "dwAlarmas", "dwAlarmasActivas", "iPisoActual", "xReconocer",
                "xViolacionInvariante"],
    "GVL_FS": ["bSalidasFS", "iEntradasFS"],
}
ALARMAS = {0x1: "puerta fuera de tiempo", 0x2: "finales contradictorios", 0x4: "dato caducado",
           0x8: "contactor sin confirmación", 0x10: "cadena abierta en marcha", 0x20: "obstáculo persistente",
           0x80: "sobrerrecorrido"}
N_PISOS = 6
T_CONF_KM_MS = 1000          # GVL_Param.T_CONF_KM del proyecto B25 (leído en línea el 2026-12-08)
LIMITE_CONTACTOR_MS = T_CONF_KM_MS + 250


def nombres_alarmas(w: int) -> list[str]:
    return [n for b, n in ALARMAS.items() if w & b]


class Planta:
    """Cabina y puertas (misma física que planta_tiempo_real.py) con puntos de inyección."""

    def __init__(self):
        self.x, self.v, self.puerta = 0.0, 0.0, 0.0
        self.iny = {}                      # nombre -> valor

    def paso(self, o, conf_sub, conf_baj):
        destino = o["GVL_Ordenes.iPisoDestino"] * ALTURA
        sube = conf_sub and o["GVL_Ordenes.xOrdenSubir"]
        baja = conf_baj and o["GVL_Ordenes.xOrdenBajar"]
        if (sube or baja) and not (sube and baja):
            d = destino - self.x
            s = 1.0 if sube else -1.0
            v_obj = s * max(V_NIVEL, min(V_MAX, math.sqrt(2 * 0.8 * A_MAX * max(abs(d) - 0.002, 0.0))))
            self.v += max(-A_MAX * DT, min(A_MAX * DT, v_obj - self.v))
            if s * (d - self.v * DT) <= 0.0:
                self.x, self.v = destino, 0.0
            else:
                self.x += self.v * DT
        else:
            self.v = 0.0                    # freno al caer el contactor
        if o["GVL_Ordenes.xOrdenAbrir"] and not o["GVL_Ordenes.xOrdenCerrar"]:
            self.puerta = min(1.0, self.puerta + DT / T_ABRIR)
        elif o["GVL_Ordenes.xOrdenCerrar"]:
            self.puerta = max(0.0, self.puerta - DT / T_CERRAR)

    def salidas(self, lote):
        x = self.x + self.iny.get("offset_pos", 0.0)
        p = round(self.x / ALTURA)
        cerrada = self.puerta <= 0.01 and not self.iny.get("cae_fc_cerrada", False)
        return {"GVL_Planta.udiIdLote": lote, "GVL_Planta.rPosCabina": x, "GVL_Planta.rVelCabina": self.v,
                "GVL_Planta.xEnZonaPuerta": abs(self.x - p * ALTURA) < 0.05,
                "GVL_Planta.xPuertaAbiertaFC": self.puerta >= 0.99, "GVL_Planta.xPuertaCerradaFC": cerrada,
                "GVL_Planta.xObstaculo": False}


class Campana:
    def __init__(self, cli, nodos, tipos, carpeta, t0):
        self.cli, self.nodos, self.tipos, self.t0 = cli, nodos, tipos, t0
        self.planta, self.lote, self.esc = Planta(), 0, "inicio"
        self.lectura = list(nodos)
        self.fev = (carpeta / "eventos.jsonl").open("w", encoding="utf-8")
        self.ftr = (carpeta / "traza.csv").open("w", newline="", encoding="utf-8")
        self.w = csv.writer(self.ftr)
        self.w.writerow(["t", "escenario", "inyeccion", "x_real", "x_informada", "v", "puerta", "fc_cerrada",
                         "estado", "orden_sub", "orden_baj", "orden_abr", "orden_cer", "conf_sub", "conf_baj",
                         "cadena", "iEntradasFS", "alarmas", "activas", "latido", "lote", "lote_eco", "destino"])
        self.o, self.conf_iny, self.congelado_desde, self.lat_ant, self.t_lat = {}, None, None, None, None
        self.ambas_ordenes = 0

    def log(self, ev, **d):
        lin = {"t": round(time.monotonic() - self.t0, 3), "escenario": self.esc, "evento": ev, **d}
        self.fev.write(json.dumps(lin, ensure_ascii=False, default=str) + "\n")
        self.fev.flush()
        print(f"{lin['t']:8.2f}s [{self.esc}] {ev}: {d}")

    async def escribir(self, d):
        await self.cli.write_values([self.nodos[k] for k in d],
                                    [ua.DataValue(ua.Variant(v, self.tipos[k])) for k, v in d.items()])

    async def ciclo(self):
        """Un paso de 50 ms: leer PLC, emular contactos, mover planta, escribir, trazar."""
        ti = time.monotonic()
        vals = await self.cli.read_values([self.nodos[k] for k in self.lectura])
        o = dict(zip(self.lectura, vals))
        self.o = o
        bob = int(o["GVL_FS.bSalidasFS"])
        cs, cb = bool(bob & 1), bool(bob & 2)            # contactos ideales siguen a las bobinas (D-19)
        if self.conf_iny == "invertida":          # se confirma el contactor del sentido contrario
            cs, cb = cb, cs
        elif self.conf_iny == "ambas":
            cs = cb = bool(o["GVL_Ordenes.xOrdenSubir"] or o["GVL_Ordenes.xOrdenBajar"]) or cs or cb
        entradas = int(cs) | int(cb) << 1 | 1 << 2
        # --- latido y eco: detección de PLC congelado desde la planta (1 s)
        lat = int(o["GVL_Ordenes.udiLatido"])
        if lat != self.lat_ant:
            self.lat_ant, self.t_lat = lat, ti
            if self.congelado_desde is not None:
                self.log("latido_reanudado", congelado_s=round(ti - self.congelado_desde, 2))
                self.congelado_desde = None
        congelado = self.t_lat is not None and ti - self.t_lat > 1.0
        if congelado and self.congelado_desde is None:
            self.congelado_desde = self.t_lat
            self.log("plc_congelado_detectado", ultimo_latido=lat, eco=int(o["GVL_Ordenes.udiIdLoteEco"]),
                     lote=self.lote, v=round(self.planta.v, 3), x=round(self.planta.x, 3))
        if congelado:
            o = {**o, "GVL_Ordenes.xOrdenSubir": False, "GVL_Ordenes.xOrdenBajar": False,
                 "GVL_Ordenes.xOrdenAbrir": False, "GVL_Ordenes.xOrdenCerrar": False}
        self.planta.paso(o, cs, cb)
        self.lote = (self.lote + 1) % 4_000_000_000
        out = self.planta.salidas(self.lote)
        await self.escribir({**out, "GVL_FS.iEntradasFS": entradas})
        if o["GVL_Ordenes.xOrdenSubir"] and o["GVL_Ordenes.xOrdenBajar"]:
            self.ambas_ordenes += 1
            self.log("INVARIANTE_ORDENES_OPUESTAS")
        p = self.planta
        self.w.writerow([round(ti - self.t0, 3), self.esc, json.dumps(p.iny) + (f" conf={self.conf_iny}" if self.conf_iny else ""),
                         round(p.x, 4), round(out["GVL_Planta.rPosCabina"], 4), round(p.v, 4), round(p.puerta, 3),
                         int(out["GVL_Planta.xPuertaCerradaFC"]), int(o["GVL_Ordenes.iEstado"]),
                         int(o["GVL_Ordenes.xOrdenSubir"]), int(o["GVL_Ordenes.xOrdenBajar"]),
                         int(o["GVL_Ordenes.xOrdenAbrir"]), int(o["GVL_Ordenes.xOrdenCerrar"]), int(cs), int(cb), 1,
                         entradas, int(o["GVL_HMI.dwAlarmas"]), int(o["GVL_HMI.dwAlarmasActivas"]), lat, self.lote,
                         int(o["GVL_Ordenes.udiIdLoteEco"]), int(o["GVL_Ordenes.iPisoDestino"])])
        await asyncio.sleep(max(0.0, DT - (time.monotonic() - ti)))

    @property
    def estado(self):
        return int(self.o.get("GVL_Ordenes.iEstado", -1))

    async def correr(self, seg, hasta=None):
        t_fin = time.monotonic() + seg
        while time.monotonic() < t_fin:
            await self.ciclo()
            if hasta is not None and hasta():
                return True
        return False

    async def reconocer(self):
        await self.escribir({"GVL_HMI.xReconocer": True})
        await self.correr(0.3)
        await self.escribir({"GVL_HMI.xReconocer": False})

    async def llamar(self, pisos):
        """Escribe solo aSolicitud[piso] por IndexRange: el servidor OPC UA del runtime 3.5.9 rechaza la escritura
        del arreglo completo con BadEncodingError (B28, 2026-12-06; confirmado en B34 el 2026-12-08)."""
        nodo = self.nodos["GVL_HMI.aSolicitud"]
        for piso in pisos:
            await nodo.write_attribute(ua.AttributeIds.Value,
                                       ua.DataValue(ua.Variant([True], ua.VariantType.Boolean)), str(piso))
        self.log("llamada", pisos=list(pisos), via="IndexRange")

    async def a_reposo(self, maximo=40):
        """Lleva el PLC a REPOSO (reconoce fallas sin causa)."""
        for _ in range(4):
            if await self.correr(maximo / 4, hasta=lambda: self.estado == 1):
                return True
            if self.estado == 8:
                self.log("reconocer", alarmas=nombres_alarmas(int(self.o["GVL_HMI.dwAlarmas"])),
                         activas=nombres_alarmas(int(self.o["GVL_HMI.dwAlarmasActivas"])))
                await self.reconocer()
        return self.estado == 1

    async def observar(self, seg, t_iny):
        """Registra tiempos de detección tras una inyección."""
        r = {"t_ordenes_off_ms": None, "t_fallo_ms": None, "alarmas": []}
        t_fin = time.monotonic() + seg
        while time.monotonic() < t_fin:
            await self.ciclo()
            ahora = (time.monotonic() - t_iny) * 1000
            o = self.o
            if r["t_ordenes_off_ms"] is None and not (o["GVL_Ordenes.xOrdenSubir"] or o["GVL_Ordenes.xOrdenBajar"]):
                r["t_ordenes_off_ms"] = round(ahora)
            if r["t_fallo_ms"] is None and self.estado == 8:
                r["t_fallo_ms"] = round(ahora)
                r["alarmas"] = nombres_alarmas(int(o["GVL_HMI.dwAlarmas"]))
        r["estado_final"] = ESTADOS[self.estado] if 0 <= self.estado < 10 else self.estado
        r["alarmas_enclavadas"] = nombres_alarmas(int(self.o["GVL_HMI.dwAlarmas"]))
        r["v_final"] = round(self.planta.v, 3)
        return r

    async def en_marcha(self, destino):
        await self.llamar([destino])
        ok = await self.correr(15, hasta=lambda: self.estado == 6 and abs(self.planta.v) > 0.3)
        self.log("en_marcha", ok=ok, x=round(self.planta.x, 3), v=round(self.planta.v, 3))
        return ok

    async def recuperacion(self):
        """Tras retirar la causa: reconocer, volver a reposo y verificar que no hay marcha sin solicitud."""
        await self.correr(0.5)
        ok = await self.a_reposo(30)
        sin_marcha = not await self.correr(2.0, hasta=lambda: self.o["GVL_Ordenes.xOrdenSubir"] or
                                           self.o["GVL_Ordenes.xOrdenBajar"])
        return {"reposo": ok, "sin_marcha_sin_solicitud": sin_marcha}


async def ejecutar(c: Campana, esc: str, args):
    c.esc = esc
    c.planta.iny, c.conf_iny = {}, None
    if not await c.a_reposo():
        return {"escenario": esc, "resultado": "no_ejecutado", "motivo": "el PLC no llegó a reposo"}
    piso = round(c.planta.x / ALTURA)
    destino = 2 if piso != 2 else 0
    if esc == "E0":
        await c.llamar([destino])
        ok = await c.correr(30, hasta=lambda: c.estado == 3 and round(c.planta.x / ALTURA) == destino)
        err = (c.planta.x - destino * ALTURA) * 1000
        return {"escenario": esc, "llego": ok, "error_nivel_mm": round(err, 2),
                "resultado": "aprobado" if ok and abs(err) <= 10 else "no_aprobado"}
    if esc == "E1":
        arriba, abajo = min(piso + 2, N_PISOS - 1), max(piso - 2, 0)
        if arriba == piso or abajo == piso:
            arriba, abajo = 4, 0
        await c.llamar([arriba, abajo])
        await c.correr(25, hasta=lambda: c.estado == 3)
        primero = round(c.planta.x / ALTURA)
        return {"escenario": esc, "solicitudes": [arriba, abajo], "primer_destino": primero,
                "ordenes_opuestas_simultaneas": c.ambas_ordenes,
                "resultado": "aprobado" if c.ambas_ordenes == 0 and primero in (arriba, abajo) else "no_aprobado"}
    if esc in ("E2", "E3", "E4", "E5"):
        if esc == "E5":
            pass                                   # en reposo: la posición informada salta sobre el último piso
        elif not await c.en_marcha(4 if piso < 4 else 0):
            return {"escenario": esc, "resultado": "no_ejecutado", "motivo": "no entró en marcha"}
        t_iny = time.monotonic()
        if esc == "E2":
            c.conf_iny = "invertida"
        elif esc == "E3":
            c.conf_iny = "ambas"
        elif esc == "E4":
            c.planta.iny = {"cae_fc_cerrada": True}
        else:
            c.planta.iny = {"offset_pos": (N_PISOS - 1) * ALTURA + 0.3 - c.planta.x}
        c.log("inyeccion", conf=c.conf_iny, **c.planta.iny)
        r = await c.observar(4.0, t_iny)
        c.planta.iny, c.conf_iny = {}, None
        c.log("retirada")
        rec = await c.recuperacion()
        esperado = {"E2": "contactor sin confirmación", "E3": "contactor sin confirmación",
                    "E4": None, "E5": "sobrerrecorrido"}[esc]
        # D-27: en E2 y E3 el PLC espera T_CONF_KM = 1 s antes de declarar la falla; el límite es ese tiempo más
        # 250 ms de comunicación (5 ciclos de 50 ms). En E4 y E5 se mantiene 1 000 ms.
        limite = LIMITE_CONTACTOR_MS if esc in ("E2", "E3") else 1000
        r["limite_paro_ms"] = limite
        paro = r["t_ordenes_off_ms"] is not None and r["t_ordenes_off_ms"] <= limite and r["v_final"] == 0.0
        # E4: el criterio es retirar la marcha y frenar; si además hay alarma se registra, no se exige
        detecto = paro if esperado is None else (r["t_fallo_ms"] is not None and
                                                 esperado in r["alarmas"] + r["alarmas_enclavadas"])
        return {"escenario": esc, **r, **rec, "alarma_esperada": esperado,
                "resultado": "aprobado" if detecto and paro and rec["reposo"] and rec["sin_marcha_sin_solicitud"]
                else "no_aprobado"}
    if esc == "E6":
        if not await c.en_marcha(4 if piso < 4 else 0):
            return {"escenario": esc, "resultado": "no_ejecutado", "motivo": "no entró en marcha"}
        print("\n>>> AHORA: en CODESYS pulse STOP (Debug > Stop). Tiene 30 s. <<<\n")
        c.log("pedir_stop")
        t_ped = time.monotonic()
        detect = await c.correr(30, hasta=lambda: c.congelado_desde is not None)
        if not detect:
            return {"escenario": esc, "resultado": "no_ejecutado", "motivo": "no se detuvo el PLC a tiempo"}
        t_det = time.monotonic()
        v_det = c.planta.v
        await c.correr(1.0)
        frenado = abs(c.planta.v) < 1e-6
        print("\n>>> AHORA: en CODESYS pulse START (Debug > Start). Tiene 60 s. <<<\n")
        c.log("pedir_start", v_al_detectar=round(v_det, 3), frenado=frenado)
        reanudo = await c.correr(60, hasta=lambda: c.congelado_desde is None)
        rec = await c.recuperacion() if reanudo else {"reposo": False, "sin_marcha_sin_solicitud": None}
        return {"escenario": esc, "deteccion_desde_pedido_s": round(t_det - t_ped, 2), "frenado_1s": frenado,
                "reanudo": reanudo, **rec,
                "resultado": "aprobado" if frenado and reanudo and rec["reposo"] and rec["sin_marcha_sin_solicitud"]
                else "no_aprobado"}
    return {"escenario": esc, "resultado": "desconocido"}


async def main(args):
    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = Path(args.salida) / f"B34_campana_fallas_{marca}"
    carpeta.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    async with Client(url=args.url, timeout=10) as cli:
        app = await buscar(cli.nodes.objects, "Application")
        nodos, tipos = {}, {}
        for gvl, vs in GVLS.items():
            g = await buscar(app, gvl, prof=8)
            for h in await g.get_children():
                n = (await h.read_browse_name()).Name
                if n in vs:
                    nodos[f"{gvl}.{n}"] = h
                    tipos[f"{gvl}.{n}"] = await h.read_data_type_as_variant_type()
        faltan = [f"{g}.{v}" for g, vs in GVLS.items() for v in vs if f"{g}.{v}" not in nodos]
        if faltan:
            raise SystemExit(f"Variables no publicadas en el B25: {faltan}")
        c = Campana(cli, nodos, tipos, carpeta, t0)
        c.log("inicio", url=args.url, escenarios=args.escenarios)
        res = []
        for esc in args.escenarios.split(","):
            r = await ejecutar(c, esc.strip(), args)
            c.esc = esc
            c.log("resultado", **r)
            res.append(r)
        c.ftr.close()
        c.fev.close()
    resumen = {"run_id": carpeta.name, "proyecto": "B25_integracion (sin modo de prueba)",
               "contactos": "emulados en Python a partir de bSalidasFS (D-19); FluidSIM no participa",
               "python": sys.version, "so": platform.platform(), "dt_s": DT, "resultados": res,
               "aprobados": sum(r["resultado"] == "aprobado" for r in res), "total": len(res),
               "ordenes_opuestas_simultaneas_en_toda_la_traza": c.ambas_ordenes}
    (carpeta / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False, default=str),
                                          encoding="utf-8")
    print(json.dumps({k: resumen[k] for k in ("aprobados", "total")}, ensure_ascii=False))
    print(f"Registro: {carpeta.resolve()}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="opc.tcp://localhost:4840")
    p.add_argument("--escenarios", default="E0,E1,E2,E3,E4,E5,E6")
    p.add_argument("--salida", default="results")
    asyncio.run(main(p.parse_args()))
