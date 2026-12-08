"""HMI administrativa (PC) del ascensor B25 — segunda HMI de la HMI dual (OE3).

La HMI del celular (WebVisu de CODESYS) es la de OPERACIÓN: llamadas, mantenimiento, ingreso con usuario.
Esta HMI de escritorio es la de ADMINISTRACIÓN/SUPERVISIÓN: muestra en una sola pantalla el estado del PLC,
la seguridad (contactores, cadena, puertas), la tendencia de la cabina, las alarmas decodificadas, la vida
consumida estimada de cada mecanismo y el registro de accesos de la HMI móvil (usuario y hora).
La pestaña «Gestión del mantenimiento» (B32, D-24) agrega los indicadores de OE3: energía estimada,
disponibilidad, incertidumbre del pronóstico (P10–P50–P90), aprovisionamiento e intervenciones.

Es de SOLO LECTURA: nunca escribe en el PLC (restricción R-04/R-11 del monitor predictivo).

Uso:
  py -m src.hmi_admin.hmi_admin                 # con CODESYS (opc.tcp://localhost:4840)
  py -m src.hmi_admin.hmi_admin --demo          # sin PLC, datos sintéticos rotulados
  Opciones: --url, --edad AÑOS (edad inicial de la instalación para la vida consumida), --periodo s
Salida: results/B28_hmi_admin_<marca>/{eventos.csv, resumen.json}
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import csv
import datetime as dt
import json
import threading
import time
from pathlib import Path

from src.hmi_admin import indicadores as I
from src.hmi_admin import modelo as M

# Paleta (fondo claro, tarjetas blancas, acentos por significado)
BG, CARD, TXT, SUB, LINEA = "#eef1f5", "#ffffff", "#111827", "#6b7280", "#e5e7eb"
HEAD, OK, AVISO, MAL, INFO, APAG = "#0f172a", "#16a34a", "#d97706", "#dc2626", "#2563eb", "#cbd5e1"
FUENTE = "Segoe UI"


# ------------------------------------------------------------------ lector OPC UA (hilo propio)
class LectorOPCUA:
    def __init__(self, url, periodo):
        self.url, self.periodo = url, periodo
        self.nombre = f"CODESYS por OPC UA ({url})"
        self.datos, self.estado, self.fin = {}, "conectando…", False
        self.lock = threading.Lock()

    async def _buscar(self, nodo, nombre, prof=0):
        if prof > 10:
            return None
        for h in await nodo.get_children():
            if (await h.read_browse_name()).Name == nombre:
                return h
        for h in await nodo.get_children():
            r = await self._buscar(h, nombre, prof + 1)
            if r is not None:
                return r
        return None

    async def _sesion(self):
        from asyncua import Client
        async with Client(url=self.url, timeout=8) as cli:
            app = await self._buscar(cli.nodes.objects, "Application")
            if app is None:
                raise RuntimeError("no se encontró Application en el servidor OPC UA")
            nodos = {}
            for gvl, vars_ in M.VARIABLES.items():
                g = await self._buscar(app, gvl, prof=8)
                if g is None:
                    continue
                for h in await g.get_children():
                    n = (await h.read_browse_name()).Name
                    if n in vars_:
                        nodos[f"{gvl}.{n}"] = h
            claves = list(nodos)
            faltan = [f"{g}.{v}" for g, vs in M.VARIABLES.items() for v in vs if f"{g}.{v}" not in nodos]
            self.estado = "conectado" + (f" (sin {len(faltan)} variables)" if faltan else "")
            while not self.fin:
                vals = await cli.read_values([nodos[k] for k in claves])
                with self.lock:
                    self.datos = dict(zip(claves, vals))
                    self.datos["_t"] = time.monotonic()
                await asyncio.sleep(self.periodo)

    async def _bucle(self):
        while not self.fin:
            try:
                await self._sesion()
            except Exception as e:  # reconexión: el runtime demo se detiene a las 2 h
                self.estado = f"sin conexión: {type(e).__name__}"
                with self.lock:
                    self.datos = {}
                await asyncio.sleep(3)

    def iniciar(self):
        threading.Thread(target=lambda: asyncio.run(self._bucle()), daemon=True).start()

    def leer(self):
        with self.lock:
            return dict(self.datos)


class LectorDemo:
    def __init__(self, periodo):
        self.fuente, self.periodo = M.FuenteDemo(), periodo
        self.nombre, self.estado, self.fin = M.FuenteDemo.nombre, "demostración", False
        self._t = time.monotonic()

    def iniciar(self):
        pass

    def leer(self):
        ahora = time.monotonic()
        d = self.fuente.leer(ahora - self._t)
        self._t = ahora
        return d


# ------------------------------------------------------------------ ventana
class HMIAdmin:
    def __init__(self, raiz, lector, edad, carpeta):
        import tkinter as tk
        self.tk, self.raiz, self.lector, self.carpeta = tk, raiz, lector, carpeta
        self.mec, self.uso = M.cargar_mecanismos(), M.cargar_uso()
        self.hist = collections.deque(maxlen=600)  # (t, z, estado)
        self.t0 = time.monotonic()
        self.ant = {}
        self.eventos = collections.deque(maxlen=200)
        self.n_eventos = 0
        self.f_ev = (carpeta / "eventos.csv").open("w", newline="", encoding="utf-8")
        self.w_ev = csv.writer(self.f_ev)
        self.w_ev.writerow(["hora", "t_s", "tipo", "detalle"])
        self.edad = tk.DoubleVar(value=edad)
        self.estados_vistos = collections.Counter()
        # indicadores de gestión (OE3, B32)
        self.cfg_e, self.pol = I.cargar_energia(), I.cargar_politica()
        self.ref_b29, self.cob_b24 = I.cargar_referencia_b29(), I.cargar_cobertura_b24()
        self.disp = I.Disponibilidad()
        self.t_ult = None
        self.viajes0 = None
        self.cont_viajes = I.ContadorSesion()  # D07: un reinicio del contador no reduce la energía
        self.interv_sesion = collections.deque(maxlen=6)
        self.ultimo = {}
        # en demostración se usa un registro aparte para no mezclar cambios ficticios con los reales
        self.ruta_sust = (I.RUTA_SUSTITUCIONES.with_name("registro_sustituciones_demo.json")
                          if isinstance(lector, LectorDemo) else I.RUTA_SUSTITUCIONES)
        self.sustituciones = I.ultima_sustitucion(I.cargar_sustituciones(self.ruta_sust))

        raiz.title("HMI administrativa — Ascensor residencial B25 (solo lectura)")
        raiz.configure(bg=BG)
        raiz.geometry("1340x740+0+0")
        raiz.minsize(1100, 680)
        try:
            raiz.state("zoomed")  # Windows: pantalla completa con barra de título
        except Exception:
            pass
        self._construir()
        raiz.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.refrescar()

    # ---------- utilidades de dibujo
    def tarjeta(self, padre, titulo, **grid):
        tk = self.tk
        f = tk.Frame(padre, bg=CARD, highlightbackground=LINEA, highlightthickness=1)
        f.grid(sticky="nsew", padx=6, pady=4, **grid)
        tk.Label(f, text=titulo.upper(), bg=CARD, fg=SUB, font=(FUENTE, 9, "bold")).pack(anchor="w", padx=12, pady=(6, 2))
        cuerpo = tk.Frame(f, bg=CARD)
        cuerpo.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        return cuerpo

    def _construir(self):
        tk = self.tk
        # encabezado
        cab = tk.Frame(self.raiz, bg=HEAD)
        cab.pack(fill="x")
        tk.Label(cab, text="Ascensor residencial · HMI administrativa", bg=HEAD, fg="white",
                 font=(FUENTE, 15, "bold")).pack(side="left", padx=16, pady=6)
        self.l_fuente = tk.Label(cab, text=self.lector.nombre, bg=HEAD, fg="#94a3b8", font=(FUENTE, 10))
        self.l_fuente.pack(side="left", padx=8)
        self.l_reloj = tk.Label(cab, text="", bg=HEAD, fg="white", font=(FUENTE, 12))
        self.l_reloj.pack(side="right", padx=16)
        self.l_estado = tk.Label(cab, text="—", bg=APAG, fg="white", font=(FUENTE, 13, "bold"), padx=14, pady=4)
        self.l_estado.pack(side="right", padx=8)
        self.l_con = tk.Label(cab, text="", bg=HEAD, fg="#94a3b8", font=(FUENTE, 10))
        self.l_con.pack(side="right", padx=8)

        cuerpo = tk.Frame(self.raiz, bg=BG)
        cuerpo.pack(fill="both", expand=True, padx=8, pady=4)
        for c, peso in enumerate((3, 5, 3)):
            cuerpo.columnconfigure(c, weight=peso)
        cuerpo.rowconfigure(1, weight=1)

        # fila de indicadores clave
        kpi = tk.Frame(cuerpo, bg=BG)
        kpi.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.kpis = {}
        for i, (k, t) in enumerate([("piso", "Piso actual"), ("dest", "Destino"), ("z", "Posición (m)"),
                                    ("v", "Velocidad (m/s)"), ("viajes", "Viajes"), ("puerta", "Ciclos de puerta"),
                                    ("km", "Maniobras KM"), ("ingresos", "Ingresos HMI"),
                                    ("energia", "Energía sesión (kWh)"), ("disp", "Disponibilidad sesión")]):
            kpi.columnconfigure(i, weight=1)
            f = tk.Frame(kpi, bg=CARD, highlightbackground=LINEA, highlightthickness=1)
            f.grid(row=0, column=i, sticky="ew", padx=6, pady=4)
            tk.Label(f, text=t, bg=CARD, fg=SUB, font=(FUENTE, 9)).pack(anchor="w", padx=10, pady=(4, 0))
            v = tk.Label(f, text="—", bg=CARD, fg=TXT, font=(FUENTE, 17, "bold"))
            v.pack(anchor="w", padx=10, pady=(0, 4))
            self.kpis[k] = v

        # pestañas: operación (lo de B28) y gestión del mantenimiento (B32)
        from tkinter import ttk
        estilo = ttk.Style()
        estilo.configure("TNotebook", background=BG, borderwidth=0)
        estilo.configure("TNotebook.Tab", font=(FUENTE, 10, "bold"), padding=(14, 4))
        nb = ttk.Notebook(cuerpo)
        nb.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=(2, 0))
        op = tk.Frame(nb, bg=BG)
        ge = tk.Frame(nb, bg=BG)
        nb.add(op, text="Operación y seguridad")
        nb.add(ge, text="Gestión del mantenimiento")
        self.nb = nb
        for marco in (op, ge):
            for c, peso in enumerate((3, 5, 3)):
                marco.columnconfigure(c, weight=peso)
            marco.rowconfigure(0, weight=3)
            marco.rowconfigure(1, weight=3)
        cuerpo = op
        self._construir_gestion(ge)

        # seguridad
        seg = self.tarjeta(cuerpo, "Seguridad y mando", row=0, column=0)
        self.luces = {}
        for k, t in [("k1", "K1 subir (contactor confirmado)"), ("k2", "K2 bajar (contactor confirmado)"),
                     ("cad", "Cadena de seguridad cerrada"), ("pa", "Puerta abierta (final de carrera)"),
                     ("pc", "Puerta cerrada (final de carrera)"), ("zona", "Cabina en zona de puerta"),
                     ("obs", "Obstáculo en la puerta"), ("mant", "Modo mantenimiento"),
                     ("inv", "Violación de invariante")]:
            fila = tk.Frame(seg, bg=CARD)
            fila.pack(fill="x", pady=0)
            c = tk.Canvas(fila, width=16, height=16, bg=CARD, highlightthickness=0)
            c.pack(side="left")
            o = c.create_oval(2, 2, 14, 14, fill=APAG, outline="")
            tk.Label(fila, text=t, bg=CARD, fg=TXT, font=(FUENTE, 9)).pack(side="left", padx=6)
            self.luces[k] = (c, o)
        self.l_fs = tk.Label(seg, text="", bg=CARD, fg=SUB, font=("Consolas", 8), justify="left")
        self.l_fs.pack(anchor="w", pady=(4, 0))

        # tendencia
        ten = self.tarjeta(cuerpo, "Posición de la cabina · últimos 120 s", row=0, column=1)
        self.cv = tk.Canvas(ten, bg=CARD, highlightthickness=0, height=190)
        self.cv.pack(fill="both", expand=True)

        # hueco: pisos y llamadas
        hue = self.tarjeta(cuerpo, "Hueco y llamadas", row=0, column=2)
        self.cv_h = tk.Canvas(hue, bg=CARD, highlightthickness=0, width=240, height=190)
        self.cv_h.pack(fill="both", expand=True)

        # alarmas
        al = self.tarjeta(cuerpo, "Alarmas", row=1, column=0)
        self.l_alarmas = tk.Label(al, text="", bg=CARD, fg=TXT, font=(FUENTE, 10), justify="left", anchor="nw")
        self.l_alarmas.pack(fill="both", expand=True, anchor="nw")

        # vida consumida
        vi = self.tarjeta(cuerpo, "Vida consumida estimada por conteo", row=1, column=1)
        barra = tk.Frame(vi, bg=CARD)
        barra.pack(fill="x")
        tk.Label(barra, text="Edad de la instalación (años):", bg=CARD, fg=SUB, font=(FUENTE, 9)).pack(side="left")
        tk.Spinbox(barra, from_=0, to=30, increment=0.5, width=6, textvariable=self.edad,
                   font=(FUENTE, 10)).pack(side="left", padx=6)
        tk.Label(barra, text="E[D] = exposición / vida media (supuestos de escenario, D-13)", bg=CARD, fg=SUB,
                 font=(FUENTE, 8)).pack(side="right")
        self.cv_v = tk.Canvas(vi, bg=CARD, highlightthickness=0, height=200)
        self.cv_v.pack(fill="both", expand=True, pady=(6, 0))

        # accesos
        ac = self.tarjeta(cuerpo, "Accesos a la HMI móvil", row=1, column=2)
        self.l_sesion = tk.Label(ac, text="", bg=CARD, fg=TXT, font=(FUENTE, 10, "bold"), justify="left")
        self.l_sesion.pack(anchor="w")
        self.l_reg = tk.Label(ac, text="", bg=CARD, fg=TXT, font=("Consolas", 10), justify="left", anchor="nw")
        self.l_reg.pack(fill="both", expand=True, anchor="nw", pady=(6, 0))

        # pie: eventos
        pie = tk.Frame(self.raiz, bg=CARD, highlightbackground=LINEA, highlightthickness=1)
        pie.pack(fill="x", padx=14, pady=(0, 6))
        tk.Label(pie, text="EVENTOS", bg=CARD, fg=SUB, font=(FUENTE, 9, "bold")).pack(anchor="w", padx=10, pady=(3, 0))
        self.l_ev = tk.Label(pie, text="", bg=CARD, fg=TXT, font=("Consolas", 9), justify="left", anchor="w")
        self.l_ev.pack(fill="x", padx=10, pady=(0, 3))
        tk.Label(self.raiz, text=f"Solo lectura: esta HMI no escribe en el PLC · Datos simulados · Registro: {self.carpeta}",
                 bg=BG, fg=SUB, font=(FUENTE, 8)).pack(anchor="w", padx=16, pady=(0, 2))

    def _construir_gestion(self, ge):
        tk = self.tk
        en = self.tarjeta(ge, "Energía estimada", row=0, column=0)
        self.l_en = tk.Label(en, text="", bg=CARD, fg=TXT, font=(FUENTE, 10), justify="left", anchor="nw")
        self.l_en.pack(fill="both", expand=True, anchor="nw")
        di = self.tarjeta(ge, "Disponibilidad", row=1, column=0)
        self.l_disp = tk.Label(di, text="", bg=CARD, fg=TXT, font=(FUENTE, 10), justify="left", anchor="nw")
        self.l_disp.pack(anchor="nw", fill="x")
        self.l_b29 = tk.Label(di, text="", bg=CARD, fg=TXT, font=("Consolas", 9), justify="left", anchor="nw")
        self.l_b29.pack(anchor="nw", fill="both", expand=True, pady=(6, 0))

        pr = self.tarjeta(ge, "Salud y vida remanente con incertidumbre (P10 · P50 · P90)", row=0, column=1,
                          rowspan=2)
        tk.Label(pr, text="Barra P10–P90 (años) · punto = P50 · roja = plazo + margen · % = vida consumida", bg=CARD, fg=SUB, font=(FUENTE, 8)).pack(anchor="w")
        self.cv_p = tk.Canvas(pr, bg=CARD, highlightthickness=0, height=300)
        self.cv_p.pack(fill="both", expand=True, pady=(4, 0))
        self.l_cob = tk.Label(pr, text="", bg=CARD, fg=SUB, font=(FUENTE, 8), justify="left", wraplength=560)
        self.l_cob.pack(anchor="w")

        ap = self.tarjeta(ge, "Aprovisionamiento de repuestos", row=0, column=2)
        self.l_ap = tk.Label(ap, text="", bg=CARD, fg=TXT, font=("Consolas", 9), justify="left", anchor="nw")
        self.l_ap.pack(fill="both", expand=True, anchor="nw")
        it = self.tarjeta(ge, "Intervenciones de mantenimiento", row=1, column=2)
        from tkinter import ttk
        sel = tk.Frame(it, bg=CARD)
        sel.pack(fill="x", pady=(0, 4))
        tk.Label(sel, text="Pieza cambiada:", bg=CARD, fg=SUB, font=(FUENTE, 9)).pack(side="left")
        self.mec_nombres = {I.NOMBRES[k]: k for k in self.mec}
        self.sel_pieza = tk.StringVar(value="")
        ttk.Combobox(sel, textvariable=self.sel_pieza, values=list(self.mec_nombres), state="readonly",
                     width=24, font=(FUENTE, 9)).pack(side="left", padx=4)
        tk.Button(sel, text="Registrar sustitución", command=self.registrar_sustitucion, font=(FUENTE, 9),
                  bg=INFO, fg="white", relief="flat", padx=6).pack(side="left")
        self.l_it = tk.Label(it, text="", bg=CARD, fg=TXT, font=("Consolas", 9), justify="left", anchor="nw")
        self.l_it.pack(fill="both", expand=True, anchor="nw")

    def registrar_sustitucion(self):
        """Registra en un archivo local que se cambió una pieza; la vida consumida de ese mecanismo vuelve a 0.
        No escribe en el PLC (R-04): el registro vive en data/registro_sustituciones.json."""
        nombre = self.sel_pieza.get()
        clave = self.mec_nombres.get(nombre)
        fila = next((f for f in self.ultimo.get("vida", []) if f["mecanismo"] == clave), None)
        if clave is None or fila is None:
            return
        usuario = (self.ultimo.get("usuario") or "").strip()
        ev = I.registrar_sustitucion(clave, fila["exposicion_total"], usuario, self.ruta_sust)
        self.sustituciones[clave] = ev["exposicion_total"]
        self.evento("sustitucion", f"{nombre} (exposición {ev['exposicion_total']:.0f})")
        self.interv_sesion.appendleft(f"{dt.datetime.now():%H:%M:%S}  cambio: {nombre}")
        self.sel_pieza.set("")

    # ---------- eventos
    def evento(self, tipo, detalle):
        hora = dt.datetime.now().strftime("%H:%M:%S")
        t = round(time.monotonic() - self.t0, 2)
        self.w_ev.writerow([hora, t, tipo, detalle])
        self.f_ev.flush()
        self.eventos.appendleft(f"{hora}  {tipo:<12} {detalle}")
        self.n_eventos += 1

    def detectar(self, d):
        est = d.get("GVL_Ordenes.iEstado")
        if est is not None and est != self.ant.get("est"):
            self.evento("estado", M.nombre_estado(est))
            self.ant["est"] = est
        al = d.get("GVL_HMI.dwAlarmas")
        if al is not None and al != self.ant.get("al"):
            nuevas = M.decodificar_alarmas(int(al) & ~int(self.ant.get("al") or 0))
            self.evento("alarma" if nuevas else "alarmas", ", ".join(nuevas) if nuevas else f"reconocidas (0x{int(al):04X})")
            self.ant["al"] = al
        reg = d.get("GVL_HMI.aRegistro")
        if reg and reg[0] and reg[0] != self.ant.get("reg"):
            if self.ant.get("reg") is not None:
                self.evento("acceso", reg[0].strip())
            self.ant["reg"] = reg[0]
        mant = d.get("GVL_HMI.xModoMantenimiento")
        if mant is not None and mant != self.ant.get("mant"):
            if self.ant.get("mant") is not None:
                txt = "entrada a modo mantenimiento" if mant else "fin de modo mantenimiento"
                self.evento("mantenimiento", txt)
                self.interv_sesion.appendleft(f"{dt.datetime.now():%H:%M:%S}  {txt}")
            self.ant["mant"] = mant
        ses = d.get("GVL_HMI.xSesionActiva")
        if ses is not None and ses != self.ant.get("ses"):
            if self.ant.get("ses") is not None:
                self.evento("sesion", "iniciada" if ses else "cerrada")
            self.ant["ses"] = ses

    # ---------- refresco
    def luz(self, k, on, color=OK):
        c, o = self.luces[k]
        c.itemconfigure(o, fill=color if on else APAG)

    def refrescar(self):
        d = self.lector.leer()
        self.l_reloj.configure(text=dt.datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))
        self.l_con.configure(text=self.lector.estado)
        calidad = I.calidad_muestra(d, time.monotonic()) if isinstance(self.lector, LectorOPCUA) else (
            "valido" if d else "ausente")
        if calidad == "valido":
            self.detectar(d)
            self.pintar(d)
        else:
            self.sin_dato(calidad)
        self.raiz.after(200, self.refrescar)

    def sin_dato(self, calidad):
        """Enlace caído o muestra caducada (D07): no se conservan tarjetas viejas ni se imputa el hueco."""
        ahora = time.monotonic()
        if self.t_ult is not None:
            self.disp.sin_observacion(ahora - self.t_ult)
        self.t_ult = ahora
        self.l_estado.configure(text="SIN DATOS" if calidad == "ausente" else "DATO CADUCADO", bg=APAG)
        for k in self.kpis:
            self.kpis[k].configure(text="—")
        self.l_alarmas.configure(text="Sin dato de alarmas", fg=SUB, font=(FUENTE, 12, "bold"))
        for k in self.luces:
            c, o = self.luces[k]
            c.itemconfigure(o, fill=APAG)

    def pintar(self, d):
        g = d.get
        est = g("GVL_Ordenes.iEstado")
        if est is not None:
            self.estados_vistos[M.nombre_estado(est)] += 1
        self.l_estado.configure(text=M.nombre_estado(est), bg=M.COLOR_ESTADO.get(int(est or 0), APAG))
        z, v = float(g("GVL_Planta.rPosCabina") or 0), float(g("GVL_Planta.rVelCabina") or 0)
        h = 2.7
        val = {"piso": g("GVL_HMI.iPisoActual"), "dest": g("GVL_Ordenes.iPisoDestino"), "z": f"{z:.2f}",
               "v": f"{v:+.2f}", "viajes": g("GVL_HMI.udiViajes"), "puerta": g("GVL_HMI.udiCiclosPuerta"),
               "km": g("GVL_HMI.udiManiobrasKM"), "ingresos": g("GVL_HMI.udiIngresos")}
        # disponibilidad y energía de la sesión (B32)
        ahora = time.monotonic()
        if self.t_ult is not None:
            self.disp.actualizar(est, ahora - self.t_ult, g("GVL_Planta.xCadenaSeguridad"))
        self.t_ult = ahora
        viajes_ses = self.cont_viajes.actualizar(g("GVL_HMI.udiViajes"))
        self.ultimo["energia"] = I.energia(self.cfg_e, viajes_ses, (ahora - self.t0) / 3600.0)
        e_s, dv = self.ultimo["energia"]["sesion_kwh"], self.disp.valor
        val["energia"] = None if e_s is None else f"{e_s:.3f}"
        val["disp"] = None if dv is None else f"{100 * dv:.1f} %"
        for k, x in val.items():
            self.kpis[k].configure(text="—" if x is None else str(x))

        self.luz("k1", g("GVL_Planta.xConfKMSubir"), INFO)
        self.luz("k2", g("GVL_Planta.xConfKMBajar"), INFO)
        cad = g("GVL_Planta.xCadenaSeguridad")
        c, o = self.luces["cad"]
        c.itemconfigure(o, fill=OK if cad else MAL)
        self.luz("pa", g("GVL_Planta.xPuertaAbiertaFC"), AVISO)
        self.luz("pc", g("GVL_Planta.xPuertaCerradaFC"), OK)
        self.luz("zona", g("GVL_Planta.xEnZonaPuerta"), OK)
        self.luz("obs", g("GVL_Planta.xObstaculo"), MAL)
        self.luz("mant", g("GVL_HMI.xModoMantenimiento"), "#7c3aed")
        self.luz("inv", g("GVL_HMI.xViolacionInvariante"), MAL)
        bs, ie = g("GVL_FS.bSalidasFS"), g("GVL_FS.iEntradasFS")
        if bs is not None:
            self.l_fs.configure(text=f"bobinas→FluidSIM {int(bs):08b}   contactos→PLC {int(ie or 0):08b}"
                                     f"   modo prueba: {'sí' if g('GVL_HMI.xModoPrueba') else 'no'}")

        # alarmas
        en, ac = g("GVL_HMI.dwAlarmas"), g("GVL_HMI.dwAlarmasActivas")
        ea = I.estado_alarmas(en, ac)
        if ea == "sin_dato":
            self.l_alarmas.configure(text="Sin dato de alarmas", fg=SUB, font=(FUENTE, 12, "bold"))
        elif ea == "sin_alarmas":
            self.l_alarmas.configure(text="✔  Sin alarmas", fg=OK, font=(FUENTE, 12, "bold"))
        else:
            act = set(M.decodificar_alarmas(ac))
            lin = [("● " if a in act else "○ ") + a + ("   (presente)" if a in act else "   (enclavada, reconocer)")
                   for a in M.decodificar_alarmas(en)]
            self.l_alarmas.configure(text="\n".join(lin) + f"\n\nPalabra: 0x{int(en or 0):08X}", fg=MAL,
                                     font=(FUENTE, 10))

        # tendencia
        t = time.monotonic()
        self.hist.append((t, z, int(est or 0)))
        self.dibujar_tendencia(t, h)
        self.dibujar_hueco(z, h, g("GVL_HMI.aSolicitud") or [], g("GVL_Ordenes.iPisoDestino"),
                           g("GVL_HMI.aLlamadaSubir") or [], g("GVL_HMI.aLlamadaBajar") or [],
                           1 if g("GVL_Ordenes.xOrdenSubir") else -1 if g("GVL_Ordenes.xOrdenBajar") else 0)
        try:
            edad = float(self.edad.get())
        except Exception:
            edad = 0.0
        filas_vida = M.vida_consumida(self.mec, self.uso, edad, float(g("GVL_HMI.udiViajes") or 0),
                                      float(g("GVL_HMI.udiCiclosPuerta") or 0),
                                      float(g("GVL_HMI.udiManiobrasKM") or 0), self.sustituciones)
        self.ultimo["vida"] = filas_vida
        self.ultimo["usuario"] = g("GVL_HMI.sUsuarioActivo")
        self.dibujar_vida(filas_vida)
        self.pintar_gestion(I.pronostico(filas_vida, self.mec, self.uso, self.pol))
        # accesos
        ses = g("GVL_HMI.xSesionActiva")
        usuario = (g("GVL_HMI.sUsuarioActivo") or "").strip()
        self.l_sesion.configure(text=(f"Sesión activa: {usuario}" if ses else "Sin sesión activa en el celular"),
                                fg=OK if ses else SUB)
        reg = [r for r in (g("GVL_HMI.aRegistro") or []) if r and r.strip()]
        self.l_reg.configure(text="Hora      Usuario\n" + ("\n".join(r.strip() for r in reg) if reg else "(sin ingresos registrados)"))
        self.l_ev.configure(text="\n".join(list(self.eventos)[:3]) or "(sin eventos todavía)")

    def pintar_gestion(self, pron):
        self.ultimo["pronostico"] = pron
        e = self.ultimo.get("energia") or {}
        if e.get("dia_kwh") is None:
            self.l_en.configure(text="Sin datos de energía por viaje (falta results/B22_*).")
        else:
            self.l_en.configure(text=(
                f"Sesión: {e['sesion_kwh']:.3f} kWh\n\n"
                f"Proyección diaria con {self.cfg_e['viajes_dia']:.0f} viajes/día:\n"
                f"  tracción   {e['traccion_dia_kwh']:5.2f} kWh/día\n"
                f"  auxiliares {e['aux_dia_kwh']:5.2f} kWh/día\n"
                f"  total      {e['dia_kwh']:5.2f} kWh/día ≈ {30 * e['dia_kwh']:.0f} kWh/mes\n\n"
                f"{1000 * self.cfg_e['kwh_viaje']:.1f} Wh por viaje (motor, media de seis casos de B22);\n"
                f"auxiliares {1000 * self.cfg_e['kw_aux']:.0f} W todo el tiempo. Estimación del modelo, no medición."))
        dv = self.disp.valor
        cb = self.disp.cobertura
        self.l_disp.configure(text=("Sesión observada: " + ("—" if dv is None else f"{100 * dv:.2f} %") +
                                    "\n(tiempo fuera de FALLO, MANTENIMIENTO y cadena abierta)" +
                                    "\nCobertura temporal: " + ("—" if cb is None else f"{100 * cb:.1f} %")),
                              fg=OK if (dv or 0) >= 0.98 else AVISO if dv else TXT)
        if self.ref_b29:
            nom = {"correctiva": "Correctiva", "preventiva_tablas": "Prev. tablas", "preventiva_sintetica": "Prev. sintética",
                   "preventiva": "Prev. sintética", "condicion": "Por condición",
                   "predictiva": "Predictiva+inv.", "sin_informacion": "Edad+inv.",
                   "predictiva_sin_stock": "Predictiva s/st", "edad_sin_stock": "Edad s/stock"}
            lin = ["Escenario Monte Carlo B29 (10 años):", "Política          Disp.   Parada  Interv/año"]
            for r in self.ref_b29:
                if r["horizonte"] == 10:
                    lin.append(f"{nom.get(r['politica'], r['politica']):<17}{100 * r['disponibilidad']:6.2f}%"
                               f"{r['parada_dias']:7.0f} d{r['intervenciones_anio']:8.2f}")
            self.l_b29.configure(text="\n".join(lin))
        else:
            self.l_b29.configure(text="(sin resultados B29)")
        self.dibujar_pronostico(pron)
        # D07: el intervalo de la HMI no es el del bosque B24; no se muestra la cobertura de B24 como si lo validara
        self.l_cob.configure(text=("Intervalo P10-P90 por la dispersión del proceso gamma sobre la vida consumida "
                                   "estimada por conteo y edad; misma regla de pedido que la política predictiva de "
                                   "B29. Su cobertura no está validada con datos."))
        urg = sorted(pron, key=lambda r: (-r["nivel"], r["fecha_pedido"]))
        lin = [f"Plazo {self.pol['plazo']:.0f} d · pedir si P10 ≤ plazo + {self.pol['margen']:.0f} d", "",
               f"  {'Repuesto':<25} Fecha de pedido"]
        for r in urg:
            marca = {3: "■", 2: "■", 1: "▲", 0: "·"}[r["nivel"]]
            cuando = "HOY" if r["nivel"] >= 2 else f"{r['fecha_pedido']:%Y-%m-%d}"
            lin.append(f"{marca} {r['nombre'][:25]:<25} {cuando}")
        lin += ["", "■ pedir ya  ▲ preparar (≤180 d)  · nada"]
        self.l_ap.configure(text="\n".join(lin))
        lin = ["Próximas sustituciones recomendadas:"]
        for r in I.proximas_intervenciones(pron, 5):
            lin.append(f"  {r['fecha_intervencion']:%Y-%m-%d}  {r['nombre']}")
        lin += ["", "Mantenimiento y cambios en esta sesión:"]
        lin += [f"  {x}" for x in self.interv_sesion] or ["  (sin entradas)"]
        self.l_it.configure(text="\n".join(lin))

    def dibujar_pronostico(self, pron):
        cv = self.cv_p
        cv.delete("all")
        w, alto = max(cv.winfo_width(), 420), max(cv.winfo_height(), 280)
        x0, x1 = 225, w - 70
        fila_h = max(20, min(34, (alto - 30) // max(1, len(pron))))
        amax = 10.0  # años en el eje
        esc = lambda a: x0 + (x1 - x0) * min(max(a, 0.0), amax) / amax
        for a in range(0, 11, 2):
            cv.create_line(esc(a), 4, esc(a), 8 + fila_h * len(pron), fill=LINEA)
            cv.create_text(esc(a), 16 + fila_h * len(pron), text=f"{a} a", fill=SUB, font=(FUENTE, 8))
        lim = (self.pol["plazo"] + self.pol["margen"]) / 365.0
        cv.create_line(esc(lim), 4, esc(lim), 8 + fila_h * len(pron), fill=MAL, dash=(3, 2))
        col = {0: OK, 1: AVISO, 2: MAL, 3: MAL}
        for i, r in enumerate(pron):
            y = 8 + i * fila_h + fila_h / 2
            cv.create_text(6, y, text=r["nombre"], fill=TXT, font=(FUENTE, 9), anchor="w")
            cv.create_text(x0 - 8, y, text=f"{100 * r['danio']:.0f} %", fill=SUB, font=(FUENTE, 8), anchor="e")
            p10, p50, p90 = (r[k] / 365.0 for k in ("p10_d", "p50_d", "p90_d"))
            cv.create_rectangle(esc(p10), y - 5, esc(p90), y + 5, fill=col[r["nivel"]], outline="")
            cv.create_oval(esc(p50) - 4, y - 4, esc(p50) + 4, y + 4, fill="white", outline=TXT)
            mas = "+" if p90 > amax else ""
            cv.create_text(x1 + 6, y, text=f"{p50:.1f} a{mas}", fill=TXT, font=(FUENTE, 8), anchor="w")

    def dibujar_tendencia(self, t, h):
        cv = self.cv
        cv.delete("all")
        w, alto = max(cv.winfo_width(), 300), max(cv.winfo_height(), 200)
        x0, y0, x1, y1 = 40, 10, w - 10, alto - 24
        zmax = 5 * h
        for k in range(6):
            y = y1 - (y1 - y0) * k * h / zmax
            cv.create_line(x0, y, x1, y, fill=LINEA)
            cv.create_text(x0 - 8, y, text=f"P{k}", fill=SUB, font=(FUENTE, 8), anchor="e")
        for s in (0, 30, 60, 90, 120):
            x = x1 - (x1 - x0) * s / 120
            cv.create_text(x, y1 + 12, text=f"-{s} s" if s else "ahora", fill=SUB, font=(FUENTE, 8))
        pts = [(x1 - (x1 - x0) * (t - ti) / 120, y1 - (y1 - y0) * zi / zmax, ei) for ti, zi, ei in self.hist
               if t - ti <= 120]
        for (xa, ya, ea), (xb, yb, _) in zip(pts, pts[1:]):
            cv.create_line(xa, ya, xb, yb, fill=M.COLOR_ESTADO.get(ea, INFO), width=3)
        cv.create_text(x1, y0, text="color = estado del PLC", fill=SUB, font=(FUENTE, 8), anchor="ne")

    def dibujar_hueco(self, z, h, sol, destino, sub=(), baj=(), sentido=0):
        cv = self.cv_h
        cv.delete("all")
        w, alto = max(cv.winfo_width(), 200), max(cv.winfo_height(), 200)
        y0, y1 = 14, alto - 14
        paso = (y1 - y0) / 6
        xs = w / 2 - 30
        cv.create_rectangle(xs, y0, xs + 60, y1, outline=LINEA, width=2)
        for k in range(6):
            yc = y1 - paso * (k + 0.5)
            llamada = k < len(sol) and sol[k]
            cv.create_text(xs - 16, yc, text=f"P{k}", fill=TXT, font=(FUENTE, 10, "bold"), anchor="e")
            cv.create_oval(xs + 76, yc - 8, xs + 92, yc + 8, fill=AVISO if llamada else APAG, outline="")
            if k < len(sub) and sub[k]:
                cv.create_text(xs + 104, yc - 1, text="▲", fill=AVISO, font=(FUENTE, 11, "bold"), anchor="w")
            if k < len(baj) and baj[k]:
                cv.create_text(xs + 120, yc - 1, text="▼", fill=AVISO, font=(FUENTE, 11, "bold"), anchor="w")
            if destino is not None and k == int(destino):
                cv.create_text(xs + 138, yc, text="destino", fill=SUB, font=(FUENTE, 8), anchor="w")
        yc = y1 - paso * (z / h + 0.5)
        cv.create_rectangle(xs + 6, yc - paso * 0.38, xs + 54, yc + paso * 0.38, fill=INFO, outline="")
        cv.create_text(xs + 30, yc, text={1: "▲ cabina", -1: "▼ cabina"}.get(sentido, "cabina"), fill="white",
                       font=(FUENTE, 8, "bold"))
        cv.create_text(xs + 84, y0 - 2, text="llamada  ▲▼ pasillo", fill=SUB, font=(FUENTE, 8), anchor="sw")

    def dibujar_vida(self, filas):
        cv = self.cv_v
        cv.delete("all")
        w = max(cv.winfo_width(), 400)
        fila_h = max(18, min(24, (max(cv.winfo_height(), 180) - 8) // max(1, len(filas))))
        x_bar, x_fin = 190, w - 120
        for i, f in enumerate(filas):
            y = 8 + i * fila_h
            frac = f["fraccion"]
            cv.create_text(6, y + 8, text=f["mecanismo"].replace("_", " "), fill=TXT, font=(FUENTE, 9), anchor="w")
            cv.create_rectangle(x_bar, y + 2, x_fin, y + 14, fill="#f1f5f9", outline="")
            cv.create_rectangle(x_bar, y + 2, x_bar + (x_fin - x_bar) * min(frac, 1.0), y + 14,
                                fill=M.color_vida(frac), outline="")
            cv.create_text(x_fin + 8, y + 8, text=f"{100 * frac:5.1f} %  · {f['anios_restantes']:.1f} a",
                           fill=TXT, font=(FUENTE, 9), anchor="w")

    def cerrar(self):
        self.lector.fin = True
        resumen = {"fuente": self.lector.nombre, "duracion_s": round(time.monotonic() - self.t0, 1),
                   "eventos": self.n_eventos, "estados_observados": dict(self.estados_vistos),
                   "edad_instalacion_anios": self.edad.get(), "solo_lectura": True,
                   "disponibilidad_sesion": self.disp.valor,
                   "energia_sesion_kwh": (self.ultimo.get("energia") or {}).get("sesion_kwh"),
                   "pronostico": [{k: (str(v) if isinstance(v, dt.date) else v) for k, v in r.items()}
                                  for r in self.ultimo.get("pronostico", [])]}
        (self.carpeta / "resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
        self.f_ev.close()
        self.raiz.destroy()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="opc.tcp://localhost:4840")
    ap.add_argument("--demo", action="store_true", help="sin PLC: datos sintéticos rotulados")
    ap.add_argument("--edad", type=float, default=0.0, help="edad inicial de la instalación (años)")
    ap.add_argument("--periodo", type=float, default=0.25, help="s entre lecturas OPC UA")
    ap.add_argument("--salida", default="results")
    a = ap.parse_args()
    carpeta = Path(a.salida) / f"B28_hmi_admin_{dt.datetime.now():%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True, exist_ok=True)
    lector = LectorDemo(a.periodo) if a.demo else LectorOPCUA(a.url, a.periodo)
    lector.iniciar()
    import tkinter as tk
    raiz = tk.Tk()
    HMIAdmin(raiz, lector, a.edad, carpeta)
    raiz.mainloop()


if __name__ == "__main__":
    main()
