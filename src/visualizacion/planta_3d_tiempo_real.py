"""B27 — Planta 3D en tiempo real (MuJoCo) en cosimulación bidireccional con CODESYS y FluidSIM.

Cadena (cada 50 ms, física a 2 ms):
  CODESYS (B25) --GVL_Ordenes--> [esta planta 3D] --GVL_Planta--> CODESYS
  CODESYS --GVL_FS.bSalidasFS--> FluidSIM (bobinas K1/K2, cadena de seguridad) --GVL_FS.iEntradasFS--> CODESYS
  La cabina solo se mueve si el PLC ordena el sentido Y FluidSIM confirma el contactor (xConfKMSubir/Bajar,
  que el PLC copia desde GVL_FS). Si se abre la cadena en FluidSIM, cae el contactor y actúa el freno.

Interfaces de operación (HMI):
  * HMI de CODESYS (visualización VIS_Operacion del proyecto B25): llamadas, estado, alarmas, reconocer.
  * Circuito de FluidSIM: bobinas, contactos y el interruptor de la cadena de seguridad.
  * Ventana 3D (visor MuJoCo) + panel de pasillo de este programa: llamadas de piso, obstáculo en la
    puerta, carga, cámara, reconocer y mantenimiento (sustituto de botoneras, mismo papel que en B25).

Dueños de señales (D-03): esta planta escribe GVL_Planta (posición, velocidad, zona, finales de carrera,
obstáculo, lote) y, como botonera/HMI, GVL_HMI.aSolicitud, xReconocer, xModoMantenimiento, xFinMantenimiento.
No escribe órdenes, confirmaciones de contactores ni la cadena de seguridad, salvo con --contactos-python
(D-19): mientras FluidSIM no pueda escribir al PLC por OPC DA ("Sync Write: cannot convert"), esta planta
emula los contactos auxiliares ideales de K1/K2 (copia los bits 0/1 de GVL_FS.bSalidasFS) y la cadena de
seguridad (casilla del panel) en GVL_FS.iEntradasFS. FluidSIM sigue mostrando las bobinas (lectura).

Uso:
  py -m src.visualizacion.planta_3d_tiempo_real                 # con CODESYS + FluidSIM (opc.tcp://localhost:4840)
  py -m src.visualizacion.planta_3d_tiempo_real --sin-plc       # demostración sin CODESYS (PLC emulado)
  py -m src.visualizacion.planta_3d_tiempo_real --contactos-python   # CODESYS real, contactos emulados (D-19)
  Opciones: --edad AÑOS (degradación de puertas), --carga KG, --camara, --viajes 3,0,5 (prueba automática).
Salida: results/B27_planta3d_<marca>/{eventos.jsonl, traza.csv, manifiesto.json}
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import json
import platform
import queue
import sys
import threading
import time
from pathlib import Path

from src.planta import parametros
from src.visualizacion.control_tiempo_real import ESTADOS, Accionamiento, OperadorPuertas, PLCEmulado, sensores
from src.visualizacion.mundo3d import CAMARAS, Mundo3D

DT_IO, DT_FIS = 0.05, 0.002
GVLS = {
    "GVL_Planta": ["udiIdLote", "rPosCabina", "rVelCabina", "xEnZonaPuerta", "xPuertaAbiertaFC",
                   "xPuertaCerradaFC", "xObstaculo", "xConfKMSubir", "xConfKMBajar", "xCadenaSeguridad"],
    "GVL_Ordenes": ["xOrdenSubir", "xOrdenBajar", "xOrdenAbrir", "xOrdenCerrar", "iPisoDestino", "iEstado"],
    "GVL_HMI": ["aSolicitud", "dwAlarmas", "iPisoActual", "udiViajes", "udiCiclosPuerta", "udiManiobrasKM",
                "xViolacionInvariante", "xReconocer", "xModoMantenimiento", "xFinMantenimiento",
                "aLlamadaSubir", "aLlamadaBajar", "xBotonAbrir", "xBotonCerrar"],
    "GVL_FS": ["bSalidasFS", "iEntradasFS"],
}
SALIDAS_PLANTA = ["GVL_Planta.udiIdLote", "GVL_Planta.rPosCabina", "GVL_Planta.rVelCabina",
                  "GVL_Planta.xEnZonaPuerta", "GVL_Planta.xPuertaAbiertaFC", "GVL_Planta.xPuertaCerradaFC",
                  "GVL_Planta.xObstaculo"]


# ------------------------------------------------------------------ enlaces con el PLC
class EnlaceOPCUA:
    """CODESYS real por OPC UA (asyncua)."""
    nombre = "CODESYS por OPC UA"

    def __init__(self, url):
        self.url = url

    async def abrir(self):
        from asyncua import Client, ua
        self.ua = ua
        self.cli = Client(url=self.url, timeout=10)
        await self.cli.connect()
        from src.adaptadores.planta_tiempo_real import buscar
        app = await buscar(self.cli.nodes.objects, "Application")
        if app is None:
            raise RuntimeError("No se encontró Application: revisar Symbol configuration del proyecto B25")
        self.nodos, self.tipos = {}, {}
        for gvl, vars_ in GVLS.items():
            g = await buscar(app, gvl, prof=8)
            if g is None:
                raise RuntimeError(f"No se encontró {gvl} en el servidor OPC UA")
            for h in await g.get_children():
                n = (await h.read_browse_name()).Name
                if n in vars_:
                    self.nodos[f"{gvl}.{n}"] = h
                    self.tipos[f"{gvl}.{n}"] = await h.read_data_type_as_variant_type()
        faltan = [f"{g}.{v}" for g, vs in GVLS.items() for v in vs if f"{g}.{v}" not in self.nodos]
        if faltan:
            raise RuntimeError(f"Variables no publicadas en OPC UA: {faltan}")
        self.lectura = list(self.nodos)

    async def leer(self, _dt):
        vals = await self.cli.read_values([self.nodos[k] for k in self.lectura])
        return dict(zip(self.lectura, vals))

    async def escribir(self, valores: dict):
        ua = self.ua
        await self.cli.write_values([self.nodos[k] for k in valores],
                                    [ua.DataValue(ua.Variant(v, self.tipos[k])) for k, v in valores.items()])

    async def llamar(self, piso, actual):
        """Llamada de piso: escribe solo el elemento aSolicitud[piso] (IndexRange).

        El servidor OPC UA del runtime 3.5.9 rechaza la escritura del arreglo completo (BadEncodingError,
        prueba B28 del 2026-12-06); si tampoco acepta IndexRange, se intenta el arreglo completo.
        """
        ua = self.ua
        nodo = self.nodos["GVL_HMI.aSolicitud"]
        try:
            await nodo.write_attribute(ua.AttributeIds.Value,
                                       ua.DataValue(ua.Variant([True], ua.VariantType.Boolean)), str(piso))
            return
        except Exception as e:
            self.error_llamada = f"IndexRange: {type(e).__name__}"
        sol = list(actual)
        sol[piso] = True
        await self.escribir({"GVL_HMI.aSolicitud": sol})

    async def bit(self, nombre, valor):
        await self.escribir({f"GVL_HMI.{nombre}": bool(valor)})

    async def pasillo(self, piso, sube):
        """Llamada de pasillo con sentido (D-21): el PLC la convierte en solicitud y apaga el piloto al atenderla."""
        ua = self.ua
        nodo = self.nodos["GVL_HMI.aLlamadaSubir" if sube else "GVL_HMI.aLlamadaBajar"]
        await nodo.write_attribute(ua.AttributeIds.Value,
                                   ua.DataValue(ua.Variant([True], ua.VariantType.Boolean)), str(piso))

    async def puerta(self, abrir):
        await self.bit("xBotonAbrir" if abrir else "xBotonCerrar", True)   # pulso: el PLC lo repone

    async def cerrar(self):
        await self.cli.disconnect()


class EnlaceEmulado:
    """Sin CODESYS: coordinador mínimo en Python; los contactores se confirman sin FluidSIM."""
    nombre = "PLC emulado en Python (demostración, sin CODESYS/FluidSIM)"

    def __init__(self, p):
        self.plc = PLCEmulado(p)
        self.cadena = True
        self.sens = None
        self.bits = {"xReconocer": False, "xModoMantenimiento": False, "xFinMantenimiento": False}
        self.pas_sub, self.pas_baj = [False] * self.plc.n, [False] * self.plc.n

    async def abrir(self):
        pass

    async def leer(self, dt_):
        if self.sens is None:
            self.sens = {"GVL_Planta.rPosCabina": 0.0, "GVL_Planta.rVelCabina": 0.0, "GVL_Planta.xPuertaAbiertaFC": True,
                         "GVL_Planta.xPuertaCerradaFC": False, "GVL_Planta.xObstaculo": False}
        o = self.plc.ciclo(dt_, self.sens)
        sub = o["GVL_Ordenes.xOrdenSubir"] and self.cadena
        baj = o["GVL_Ordenes.xOrdenBajar"] and self.cadena
        if not self.cadena and self.plc.estado == 6:
            self.plc.alarmas |= 8
            self.plc.estado, self.plc.t_estado = 8, 0.0
        o.update({"GVL_Planta.xConfKMSubir": sub, "GVL_Planta.xConfKMBajar": baj,
                  "GVL_Planta.xCadenaSeguridad": self.cadena, "GVL_HMI.udiManiobrasKM": 2 * self.plc.viajes,
                  "GVL_HMI.xViolacionInvariante": False, "GVL_FS.bSalidasFS": int(sub) | int(baj) << 1,
                  "GVL_FS.iEntradasFS": int(sub) | int(baj) << 1 | int(self.cadena) << 2, **{f"GVL_HMI.{k}": v for k, v in self.bits.items()}})
        sol = o["GVL_HMI.aSolicitud"]
        for k in range(self.plc.n):
            if not sol[k]:
                self.pas_sub[k] = self.pas_baj[k] = False
        o.update({"GVL_HMI.aLlamadaSubir": list(self.pas_sub), "GVL_HMI.aLlamadaBajar": list(self.pas_baj),
                  "GVL_HMI.xBotonAbrir": False, "GVL_HMI.xBotonCerrar": False})
        return o

    async def escribir(self, valores):
        self.sens = {**(self.sens or {}), **valores}

    async def llamar(self, piso, actual):
        self.plc.solicitud[piso] = True

    async def pasillo(self, piso, sube):
        (self.pas_sub if sube else self.pas_baj)[piso] = True
        self.plc.solicitud[piso] = True

    async def puerta(self, abrir):
        pass   # el coordinador emulado no modela los botones de puerta (solo con CODESYS)

    async def bit(self, nombre, valor):
        self.bits[nombre] = bool(valor)
        if nombre == "xReconocer" and valor:
            self.plc.reconocer()
        if nombre == "xModoMantenimiento":
            if valor:
                self.plc.estado, self.plc.solicitud = 9, [False] * self.plc.n
            elif self.plc.estado == 9:
                self.plc.estado = 4

    async def cerrar(self):
        pass


# ------------------------------------------------------------------ panel de pasillo (Tk, hilo propio)
def panel(comandos: queue.Queue, estado: dict, n_pisos: int, emulado: bool, con_cadena: bool = False):
    import tkinter as tk
    from tkinter import ttk
    raiz = tk.Tk()
    raiz.title("Planta 3D — botonera y panel de supervisión (sustituto de HMI de pasillo)")
    raiz.attributes("-topmost", True)
    raiz.geometry("+20+40")
    f = ttk.Frame(raiz, padding=8)
    f.grid()
    # botonera: cabina (Piso k) + pasillo con sentido (▲ / ▼) por piso
    bot = ttk.Frame(f)
    bot.grid(row=0, column=0, rowspan=12, sticky="nw", padx=(0, 10))
    ttk.Label(bot, text="Cabina", font=("Segoe UI", 9, "bold")).grid(row=0, column=0)
    ttk.Label(bot, text="Pasillo", font=("Segoe UI", 9, "bold")).grid(row=0, column=1, columnspan=2)
    botones, pas = [], []
    for k in reversed(range(n_pisos)):
        r = 1 + (n_pisos - 1 - k)
        b = tk.Button(bot, text=f"Piso {k}", width=8, command=lambda k=k: comandos.put(("llamar", k)))
        b.grid(row=r, column=0, pady=1, sticky="w")
        botones.append((k, b))
        for col, sube, txt in ((1, True, "▲"), (2, False, "▼")):
            if (sube and k == n_pisos - 1) or (not sube and k == 0):
                continue
            bp = tk.Button(bot, text=txt, width=3, command=lambda k=k, s=sube: comandos.put(("pasillo", k, s)))
            bp.grid(row=r, column=col, padx=1, pady=1)
            pas.append((k, sube, bp))
    puertas = ttk.Frame(bot)
    puertas.grid(row=n_pisos + 1, column=0, columnspan=3, pady=(6, 0), sticky="w")
    tk.Button(puertas, text="◀▶ Abrir", width=9, command=lambda: comandos.put(("puerta", True))).grid(row=0, column=0)
    tk.Button(puertas, text="▶◀ Cerrar", width=9, command=lambda: comandos.put(("puerta", False))).grid(row=0, column=1, padx=2)
    sentido = tk.Label(bot, text="■ DETENIDO", font=("Segoe UI", 12, "bold"), fg="#6b7280")
    sentido.grid(row=n_pisos + 2, column=0, columnspan=3, pady=(6, 0), sticky="w")
    obst = tk.BooleanVar(value=False)
    ttk.Checkbutton(f, text="Obstáculo en la puerta", variable=obst,
                    command=lambda: comandos.put(("obstaculo", obst.get()))).grid(row=1, column=1, columnspan=2, sticky="w")
    ttk.Button(f, text="Reconocer alarmas", command=lambda: comandos.put(("reconocer",))).grid(row=2, column=1, sticky="w")
    mant = tk.BooleanVar(value=False)
    ttk.Checkbutton(f, text="Modo mantenimiento", variable=mant,
                    command=lambda: comandos.put(("mantenimiento", mant.get()))).grid(row=3, column=1, sticky="w")
    ttk.Label(f, text="Carga (kg)").grid(row=4, column=1, sticky="w")
    carga = tk.Scale(f, from_=0, to=450, orient="horizontal", resolution=75, length=150,
                     command=lambda v: comandos.put(("carga", float(v))))
    carga.grid(row=4, column=2, sticky="w")
    ttk.Label(f, text="Cámara").grid(row=5, column=1, sticky="w")
    cam = tk.StringVar(value=estado.get("camara", "seguimiento"))
    ttk.OptionMenu(f, cam, cam.get(), *CAMARAS, command=lambda v: comandos.put(("camara", v))).grid(row=5, column=2, sticky="w")
    if emulado or con_cadena:
        cad = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Cadena de seguridad cerrada", variable=cad,
                        command=lambda: comandos.put(("cadena", cad.get()))).grid(row=6, column=1, columnspan=2, sticky="w")
    info = tk.Label(f, text="", justify="left", font=("Consolas", 10), anchor="w")
    info.grid(row=0, column=3, rowspan=10, padx=12, sticky="nw")

    def refrescar():
        if estado.get("fin"):
            raiz.destroy()
            return
        sol = estado.get("solicitud", [False] * n_pisos)
        for k, b in botones:
            b.configure(bg="#f5a524" if k < len(sol) and sol[k] else "#e6e6e6")
        ls, lb = estado.get("pas_sub", []), estado.get("pas_baj", [])
        for k, sube, b in pas:
            on = (ls if sube else lb)[k] if k < len(ls if sube else lb) else False
            b.configure(bg="#f5a524" if on else "#e6e6e6")
        sen = estado.get("sentido", 0)
        sentido.configure(text={1: "▲ SUBIENDO", -1: "▼ BAJANDO"}.get(sen, "■ DETENIDO"),
                          fg={1: "#2563eb", -1: "#2563eb"}.get(sen, "#6b7280"))
        info.configure(text=estado.get("texto", ""))
        raiz.after(150, refrescar)

    raiz.protocol("WM_DELETE_WINDOW", lambda: (comandos.put(("salir",)), raiz.destroy()))
    refrescar()
    raiz.mainloop()


# ------------------------------------------------------------------ bucle principal
async def ejecutar(a):
    import mujoco
    import mujoco.viewer
    p, _ = parametros.cargar()
    h = p["edificio.altura_piso"]
    n_pisos = int(p["edificio.n_paradas"])
    marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = Path(a.salida) / f"B27_planta3d_{marca}"
    carpeta.mkdir(parents=True, exist_ok=True)
    fev = (carpeta / "eventos.jsonl").open("w", encoding="utf-8")
    t0 = time.monotonic()

    def log(ev, **d):
        lin = {"t": round(time.monotonic() - t0, 3), "evento": ev, **d}
        fev.write(json.dumps(lin, ensure_ascii=False, default=str) + "\n")
        fev.flush()
        print(f"{lin['t']:8.2f}s  {ev}: {d}", flush=True)

    # --- estado de degradación del operador de puertas (opcional, desde el escenario B26)
    fric, kt, salud = p["puertas.friccion_rodillos"], p["puertas.motor_kt"], None
    if a.edad > 0:
        from src.visualizacion.escenario import Escenario
        c = Escenario(semilla=a.semilla, edad_inicial_anios=a.edad).siguiente()
        fric, kt = c.friccion_puerta_N, c.kt_puerta
        salud = {m: round(1 - c.danio_est[m], 2) for m in c.danio_est}
    mundo = Mundo3D(p, renderizar=False)
    mundo.colocar(0.0, puerta_abierta=True)
    mundo.fijar_carga(a.carga)
    mundo.fijar_puerta(fric, kt)
    acc, op = Accionamiento(p, a.carga), OperadorPuertas(p)
    enlace = EnlaceEmulado(p) if a.sin_plc else EnlaceOPCUA(a.url)
    await enlace.abrir()
    log("inicio", enlace=enlace.nombre, edad_anios=a.edad, friccion_puerta_N=round(fric, 2), kt=round(kt, 4),
        carga_kg=a.carga, salud_estimada=salud)

    comandos, estado_panel = queue.Queue(), {"camara": a.camara}
    if not a.sin_panel:
        threading.Thread(target=panel, args=(comandos, estado_panel, n_pisos, a.sin_plc, a.contactos_python),
                         daemon=True).start()
    visor = mujoco.viewer.launch_passive(mundo.m, mundo.d, show_left_ui=False, show_right_ui=False)
    id_cam = lambda n: mujoco.mj_name2id(mundo.m, mujoco.mjtObj.mjOBJ_CAMERA, n)
    with visor.lock():
        visor.cam.type = mujoco.mjtCamera.mjCAMERA_FIXED
        visor.cam.fixedcamid = id_cam(a.camara)

    traza = (carpeta / "traza.csv").open("w", newline="", encoding="utf-8")
    w = csv.writer(traza)
    w.writerow(["t", "z", "v", "x_puerta", "estado", "orden_sub", "orden_baj", "conf_sub", "conf_baj", "cadena",
                "orden_abr", "orden_cer", "destino", "freno", "fuerza_N", "puerta_saturada", "alarmas"])
    pendientes = [int(x) for x in a.viajes.split(",")] if a.viajes else []
    solicitado, llegadas, latencias, t_orden = None, [], [], {}
    obstaculo, lote, n, recon_fin, n_recon = False, 0, 0, None, 0
    cadena_py, entradas_ant = True, None   # D-19: contactos auxiliares y cadena emulados en Python
    estado_ant, orden_ant, conf_ant, freno_ant = None, (False, False), (False, False), None
    t_lim = time.monotonic() + a.tiempo_max if a.tiempo_max else None
    o = await enlace.leer(DT_IO)
    try:
        while visor.is_running() and (t_lim is None or time.monotonic() < t_lim):
            ti = time.monotonic()
            # --- comandos del panel
            while not comandos.empty():
                cmd = comandos.get()
                if cmd[0] == "salir":
                    t_lim = 0
                elif cmd[0] == "llamar":
                    try:
                        await enlace.llamar(cmd[1], o["GVL_HMI.aSolicitud"]); log("llamada_panel", piso=cmd[1])
                    except Exception as e:
                        log("llamada_rechazada", piso=cmd[1], error=type(e).__name__)
                elif cmd[0] == "pasillo":
                    try:
                        await enlace.pasillo(cmd[1], cmd[2]); log("llamada_pasillo", piso=cmd[1], sentido="sube" if cmd[2] else "baja")
                    except Exception as e:
                        log("llamada_rechazada", piso=cmd[1], error=type(e).__name__)
                elif cmd[0] == "puerta":
                    try:
                        await enlace.puerta(cmd[1]); log("boton_puerta", accion="abrir" if cmd[1] else "cerrar")
                    except Exception as e:
                        log("boton_rechazado", error=type(e).__name__)
                elif cmd[0] == "obstaculo":
                    obstaculo = cmd[1]; log("obstaculo", presente=obstaculo)
                elif cmd[0] == "reconocer":
                    await enlace.bit("xReconocer", True); recon_fin = n + 6; log("reconocer_panel")
                elif cmd[0] == "mantenimiento":
                    await enlace.bit("xModoMantenimiento", cmd[1])
                    if not cmd[1]:
                        await enlace.bit("xFinMantenimiento", True); recon_fin = n + 6
                    log("mantenimiento", activo=cmd[1])
                elif cmd[0] == "carga" and abs(mundo.v) < 1e-3:
                    with visor.lock():
                        mundo.fijar_carga(cmd[1])
                    acc.fijar_carga(cmd[1])
                elif cmd[0] == "camara":
                    with visor.lock():
                        visor.cam.fixedcamid = id_cam(cmd[1])
                elif cmd[0] == "cadena" and a.sin_plc:
                    enlace.cadena = cmd[1]; log("cadena_seguridad", cerrada=cmd[1])
                elif cmd[0] == "cadena" and a.contactos_python:
                    cadena_py = cmd[1]; log("cadena_seguridad", cerrada=cmd[1], origen="panel (D-19)")
            if recon_fin is not None and n >= recon_fin:
                await enlace.bit("xReconocer", False)
                await enlace.bit("xFinMantenimiento", False)
                recon_fin = None
            # --- PLC → planta
            o = await enlace.leer(DT_IO)
            if a.contactos_python and not a.sin_plc:
                # contactos auxiliares ideales: siguen a las bobinas que manda el PLC (un ciclo de retardo)
                bob = int(o["GVL_FS.bSalidasFS"])
                entradas = (bob & 1) | (bob & 2) | (int(cadena_py) << 2)
                if entradas != entradas_ant:
                    await enlace.escribir({"GVL_FS.iEntradasFS": entradas})
                    entradas_ant = entradas
            est = int(o["GVL_Ordenes.iEstado"])
            sub = bool(o["GVL_Ordenes.xOrdenSubir"] and o["GVL_Planta.xConfKMSubir"])
            baj = bool(o["GVL_Ordenes.xOrdenBajar"] and o["GVL_Planta.xConfKMBajar"])
            destino = int(o["GVL_Ordenes.iPisoDestino"]) * h
            abrir, cerrar = bool(o["GVL_Ordenes.xOrdenAbrir"]), bool(o["GVL_Ordenes.xOrdenCerrar"])
            # --- física (25 pasos de 2 ms) con el modelo bloqueado para el visor
            sat, f = False, 0.0
            with visor.lock():
                for _ in range(int(round(DT_IO / DT_FIS))):
                    f, freno = acc.paso(DT_FIS, mundo.z, mundo.v, destino, sub or baj)
                    if freno != freno_ant:
                        mundo.freno(freno); freno_ant = freno
                    fd = op.paso(DT_FIS, mundo.x_puerta, float(mundo.d.qvel[mundo.va["j_hoja_izq"]]), abrir, cerrar, obstaculo)
                    mundo.paso_fuerzas(f, fd)
                    sat |= mundo.saturada()
                mundo.actualizar_visual()
                mundo.llamadas(list(o["GVL_HMI.aSolicitud"]))
                mundo.lamparas(k1=bool(o["GVL_Planta.xConfKMSubir"]), k2=bool(o["GVL_Planta.xConfKMBajar"]),
                               cadena=bool(o["GVL_Planta.xCadenaSeguridad"]), fallo=est == 8)
                mundo.color_cabina("FALLO" if est == 8 else "MANTENIMIENTO" if est == 9 else "EN SERVICIO")
            # --- planta → PLC
            lote = (lote + 1) % 4_000_000_000
            s = sensores(mundo.z, mundo.v, mundo.x_puerta, p, obstaculo, cerrar)
            await enlace.escribir({"GVL_Planta.udiIdLote": lote, **{k: s[k] for k in SALIDAS_PLANTA[1:]}})
            visor.sync()
            n += 1
            # --- arranque: el PLC arranca en FALLO sin datos de planta; Reconocer tras 1 s (como en B25)
            if est == 8 and n > 20 and recon_fin is None and n_recon < 3 and not llegadas and pendientes:
                await enlace.bit("xReconocer", True); recon_fin, n_recon = n + 6, n_recon + 1
                log("reconocer_arranque", alarmas=int(o["GVL_HMI.dwAlarmas"]))
            # --- latencia orden → confirmación del contactor (pasa por FluidSIM)
            orden = (bool(o["GVL_Ordenes.xOrdenSubir"]), bool(o["GVL_Ordenes.xOrdenBajar"]))
            conf = (bool(o["GVL_Planta.xConfKMSubir"]), bool(o["GVL_Planta.xConfKMBajar"]))
            for i, nom in enumerate(("K1_subir", "K2_bajar")):
                if orden[i] and not orden_ant[i]:
                    t_orden[nom] = ti
                if conf[i] and not conf_ant[i] and nom in t_orden:
                    lat = (ti - t_orden.pop(nom)) * 1000
                    latencias.append(lat)
                    log("confirmacion_contactor", contactor=nom, latencia_ms=round(lat, 1))
            orden_ant, conf_ant = orden, conf
            if est != estado_ant:
                log("estado", estado=ESTADOS[est] if 0 <= est < 10 else est, z=round(mundo.z, 4),
                    alarmas=int(o["GVL_HMI.dwAlarmas"]))
                if est == 3 and solicitado is not None:
                    err = mundo.z - solicitado * h
                    llegadas.append({"piso": solicitado, "error_nivel_mm": round(float(err) * 1000, 2), "t_s": round(ti - t0, 2)})
                    log("llegada", piso=solicitado, error_nivel_mm=round(float(err) * 1000, 2))
                    solicitado = None
                estado_ant = est
            if est == 1 and solicitado is None and pendientes:
                solicitado = pendientes.pop(0)
                try:
                    await enlace.llamar(solicitado, [False] * n_pisos)
                    log("llamada_secuencia", piso=solicitado, via=getattr(enlace, "error_llamada", None) or "IndexRange")
                except Exception as e:
                    log("llamada_rechazada", piso=solicitado, error=type(e).__name__)
                    break
            elif est == 1 and solicitado is None and a.viajes and not pendientes:
                log("fin_secuencia")
                break
            w.writerow([round(ti - t0, 3), round(mundo.z, 4), round(mundo.v, 4), round(mundo.x_puerta, 4), est,
                        int(orden[0]), int(orden[1]), int(conf[0]), int(conf[1]),
                        int(o["GVL_Planta.xCadenaSeguridad"]), int(abrir), int(cerrar),
                        int(o["GVL_Ordenes.iPisoDestino"]), int(bool(freno_ant)), round(f, 1), int(sat),
                        int(o["GVL_HMI.dwAlarmas"])])
            # --- texto del panel y del visor
            nom_est = ESTADOS[est] if 0 <= est < 10 else str(est)
            txt = (f"Enlace: {enlace.nombre}\n"
                   f"Estado PLC : {nom_est}\n"
                   f"Piso       : {round(mundo.z / h)}   destino {int(o['GVL_Ordenes.iPisoDestino'])}\n"
                   f"Posición   : {mundo.z:6.3f} m   v = {mundo.v:5.2f} m/s\n"
                   f"Puerta     : {100 * mundo.x_puerta / op.carrera:5.1f} % abierta{'  (motor saturado)' if sat else ''}\n"
                   f"Contactores: K1 {'ON ' if conf[0] else 'off'}  K2 {'ON ' if conf[1] else 'off'}"
                   f"   cadena {'cerrada' if o['GVL_Planta.xCadenaSeguridad'] else 'ABIERTA'}\n"
                   f"Freno      : {'aplicado' if freno_ant else 'liberado'}\n"
                   f"Alarmas    : 0x{int(o['GVL_HMI.dwAlarmas']):08X}\n"
                   f"Viajes PLC : {int(o['GVL_HMI.udiViajes'])}   ciclos puerta {int(o['GVL_HMI.udiCiclosPuerta'])}\n"
                   f"Latencia KM: {(f'{latencias[-1]:.0f} ms' if latencias else '—')}\n")
            txt += (f"Puerta: fricción {fric:.1f} N, kt {kt:.3f} N·m/A (edad {a.edad:.1f} años)\n"
                    "Datos simulados, parámetros de escenario")
            estado_panel.update({"texto": txt, "solicitud": list(o["GVL_HMI.aSolicitud"]),
                                 "pas_sub": list(o.get("GVL_HMI.aLlamadaSubir", [])),
                                 "pas_baj": list(o.get("GVL_HMI.aLlamadaBajar", [])),
                                 "sentido": 1 if orden[0] else -1 if orden[1] else 0})
            try:
                visor.set_texts((mujoco.mjtFontScale.mjFONTSCALE_150, mujoco.mjtGridPos.mjGRID_TOPLEFT,
                                 f"{ESTADOS[est] if 0 <= est < 10 else est}\nPiso {round(mundo.z / h)}",
                                 f"z = {mundo.z:.2f} m\nv = {mundo.v:.2f} m/s"))
            except Exception:
                pass
            await asyncio.sleep(max(0.0, DT_IO - (time.monotonic() - ti)))
    finally:
        estado_panel["fin"] = True
        traza.close()
        visor.close()
    final = await enlace.leer(DT_IO)
    await enlace.cerrar()
    resumen = {
        "enlace": enlace.nombre, "viajes_pedidos": a.viajes, "llegadas": llegadas, "viajes_completos": len(llegadas),
        "error_nivel_mm_max": max((abs(x["error_nivel_mm"]) for x in llegadas), default=None),
        "latencia_contactor_ms": {"n": len(latencias), "min": round(min(latencias), 1) if latencias else None,
                                  "max": round(max(latencias), 1) if latencias else None},
        "violacion_invariante": bool(final["GVL_HMI.xViolacionInvariante"]),
        "alarmas_final": int(final["GVL_HMI.dwAlarmas"]),
    }
    if a.viajes:
        resumen["aprobado"] = (len(llegadas) == len(a.viajes.split(",")) and not resumen["violacion_invariante"]
                               and resumen["alarmas_final"] == 0)
    log("resumen", **resumen)
    manif = {"run_id": carpeta.name, "etiqueta_evidencia": "salida de cosimulación integrada (planta 3D MuJoCo)",
             "argumentos": vars(a), "dt_io_s": DT_IO, "dt_fisica_s": DT_FIS, "python": sys.version,
             "mujoco": mujoco.__version__, "so": platform.platform(), "puerta": {"friccion_N": fric, "kt": kt},
             "salud_estimada": salud, "resumen": resumen,
             "contactos": ("emulados en Python a partir de bSalidasFS (D-19); FluidSIM solo lectura"
                           if a.contactos_python else "FluidSIM por OPC DA")}
    (carpeta / "manifiesto.json").write_text(json.dumps(manif, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    fev.close()
    print(f"\nRegistro guardado en: {carpeta.resolve()}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="opc.tcp://localhost:4840")
    ap.add_argument("--sin-plc", action="store_true", help="demostración sin CODESYS/FluidSIM (PLC emulado)")
    ap.add_argument("--edad", type=float, default=0.0, help="años de servicio del operador de puertas (degradación)")
    ap.add_argument("--semilla", type=int, default=7)
    ap.add_argument("--carga", type=float, default=150.0)
    ap.add_argument("--camara", choices=list(CAMARAS), default="seguimiento")
    ap.add_argument("--viajes", default="", help="secuencia automática de llamadas, p. ej. 3,0,5,2 (prueba)")
    ap.add_argument("--tiempo-max", type=float, default=0.0, help="s; 0 = hasta cerrar la ventana")
    ap.add_argument("--sin-panel", action="store_true")
    ap.add_argument("--contactos-python", action="store_true",
                    help="emula contactos auxiliares K1/K2 y cadena en GVL_FS.iEntradasFS (D-19)")
    ap.add_argument("--salida", default="results")
    asyncio.run(ejecutar(ap.parse_args()))


if __name__ == "__main__":
    main()
