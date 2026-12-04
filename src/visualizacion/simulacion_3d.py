"""B26 — Simulación animada 3D del ascensor con MuJoCo y tablero de indicadores.

Qué muestra
  * Izquierda: el pozo, la cabina con sus puertas, el contrapeso, la polea y los cables simulados con
    MuJoCo (cuerpos rígidos, gravedad, inercia equivalente del motor, fricción de guías y de rodillos).
  * Derecha: indicadores clave: fecha simulada, estado, piso, carga, posición (modelo vs MuJoCo),
    corriente del motor (sensor virtual), salud y RUL por mecanismo, indicadores de condición,
    disponibilidad, mantenimientos, fallos y pedidos de repuesto.

De dónde salen los datos (nada se inventa en este archivo)
  * Parámetros: config/parametros_caso.yaml y config/degradacion.yaml.
  * Viajes y puertas: src/planta (perfil con jerk limitado, dinámica inversa, degradación).
  * Sensores: src/sensores/virtuales.py.
  * Estimación de daño, RUL y política: src/visualizacion/escenario.py, calibrado con la campaña B24.

Física en MuJoCo
  * Cabina: junta prismática vertical; masa = cabina + carga del viaje; fricción de guías 120 N.
  * Contrapeso y polea acoplados a la cabina con restricciones de igualdad (suspensión 1:1); la polea
    lleva la inercia propia + la del motor reflejada por el reductor (i²).
  * Accionamiento: fuerza = f_polea del modelo de tracción (prealimentación) + PD de seguimiento.
    El error de seguimiento mide la coherencia entre el modelo Python y la física de MuJoCo.
  * Puertas: cada hoja es una junta prismática con fricción de rodillos (degradada) y una fuerza máxima
    limitada por la constante de par del motor (degradada). Con desgaste, la hoja se satura y tarda más:
    el tiempo de puerta medido en MuJoCo sale de la física, no se impone.

Uso
  py -m src.visualizacion.simulacion_3d                      # ventana interactiva
  py -m src.visualizacion.simulacion_3d --video results\\B26.mp4 --anios 10
Opciones: --anios, --acelerar (veces tiempo real), --semilla, --edad-inicial (años), --camara, --sin-3d (prueba).
Ver también: render_presentacion.py (imágenes y clips), headless.py (sin render), planta_3d_tiempo_real.py.

Etiqueta de evidencia: demostración visual con modelos de escenario; no sustituye la campaña del OE4.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

import matplotlib
import numpy as np

from src.visualizacion.escenario import MECANISMOS, NOMBRE_CORTO, Escenario
from src.visualizacion.mundo3d import CAMARAS, Mundo2D, Mundo3D  # noqa: F401  (construir_mjcf vive en mundo3d)

# ------------------------------------------------------------------ estilo (paleta validada del proyecto)
AZUL, NARANJA, AGUA, VIOLETA = "#257de0", "#f47230", "#00b894", "#6a4ce2"
TEXTO, TEXTO2, REJILLA = "#191919", "#666666", "#e6e6e6"
OK, AVISO, CRITICO = "#2e9d5b", "#e0a400", "#d64545"


# ------------------------------------------------------------------ tablero
class Tablero:
    def __init__(self, esc: Escenario, alto_img=720, ancho_img=560):
        import matplotlib.pyplot as plt
        from matplotlib.gridspec import GridSpec
        self.plt, self.esc = plt, esc
        plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
        self.fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
        gs = GridSpec(4, 3, figure=self.fig, width_ratios=[1.05, 1, 1], height_ratios=[0.62, 1, 1, 1],
                      left=0.01, right=0.985, top=0.95, bottom=0.05, wspace=0.28, hspace=0.55)
        self.ax_img = self.fig.add_subplot(gs[:, 0]); self.ax_img.axis("off")
        self.im = self.ax_img.imshow(np.zeros((alto_img, ancho_img, 3), np.uint8), interpolation="nearest", animated=True)
        self.ax_txt = self.fig.add_subplot(gs[0, 1:]); self.ax_txt.axis("off")
        self.txt = self.ax_txt.text(0, 1, "", va="top", ha="left", family="DejaVu Sans Mono", fontsize=9, color=TEXTO,
                                    animated=True)
        self.ax_ev = self.txt  # eventos dentro del mismo bloque
        self.ax_z = self.fig.add_subplot(gs[1, 1]); self.ax_i = self.fig.add_subplot(gs[1, 2])
        self.ax_salud = self.fig.add_subplot(gs[2, 1]); self.ax_rul = self.fig.add_subplot(gs[2, 2])
        self.ax_tend = self.fig.add_subplot(gs[3, 1]); self.ax_disp = self.fig.add_subplot(gs[3, 2])
        self.fig.suptitle("Ascensor residencial — cosimulación 3D (MuJoCo) con monitor predictivo  ·  datos simulados, "
                          "parámetros de escenario", x=0.01, ha="left", fontsize=11, color=TEXTO)
        for ax in (self.ax_z, self.ax_i, self.ax_salud, self.ax_rul, self.ax_tend, self.ax_disp):
            ax.grid(True, color=REJILLA, lw=0.8); ax.set_axisbelow(True)
            for s in ("top", "right"): ax.spines[s].set_visible(False)
            ax.tick_params(colors=TEXTO2, labelsize=7)
        self._lineas_viaje()
        self._barras()
        self.hist_t, self.hist_disp = [], []
        self.hist_ind = {k: [] for k in ("vib_p90", "temp_reductor_C", "retardo_km_ms", "t_apertura_s")}
        self.ref_ind = {}
        self.eventos = deque(maxlen=6)
        self.fondo = None
        self.fig.canvas.mpl_connect("draw_event", self._capturar_fondo)

    def _capturar_fondo(self, _evento=None):
        """Dibujo en dos capas (blitting): lo estático se dibuja una vez por ciclo, lo animado cada cuadro."""
        self.fondo = self.fig.canvas.copy_from_bbox(self.fig.bbox)

    def _lineas_viaje(self):
        ax = self.ax_z
        ax.set_title("Posición de la cabina en el viaje actual", loc="left", fontsize=9, color=TEXTO)
        ax.set_xlabel("t (s)", color=TEXTO2); ax.set_ylabel("z (m)", color=TEXTO2)
        (self.l_zref,) = ax.plot([], [], color=TEXTO2, lw=1.5, ls="--", label="Referencia (modelo Python)")
        (self.l_z,) = ax.plot([], [], color=AZUL, lw=2, label="MuJoCo", animated=True)
        ax.legend(frameon=False, fontsize=7, loc="upper left")
        ax = self.ax_i
        ax.set_title("Corriente del motor de tracción (sensor externo virtual)", loc="left", fontsize=9, color=TEXTO)
        ax.set_xlabel("t (s)", color=TEXTO2); ax.set_ylabel("A", color=TEXTO2)
        (self.l_i,) = ax.plot([], [], color=NARANJA, lw=1.5, animated=True)

    def _barras(self):
        y = np.arange(len(MECANISMOS))
        nombres = [NOMBRE_CORTO[m] for m in MECANISMOS]
        ax = self.ax_salud
        ax.set_title("Salud estimada 1 − D̂   (▏ = salud real del modelo)", loc="left", fontsize=9, color=TEXTO)
        self.b_salud = ax.barh(y, np.ones(len(y)), color=OK, height=0.62)
        self.m_real = ax.scatter(np.ones(len(y)), y, marker="|", s=120, color=TEXTO, zorder=3)
        ax.set_yticks(y, nombres); ax.invert_yaxis(); ax.set_xlim(0, 1)
        ax = self.ax_rul
        ax.set_title("RUL estimado, días   (barra: media · ▏ p10 · línea roja: plazo repuesto + 30 d)", loc="left", fontsize=9, color=TEXTO)
        self.b_rul = ax.barh(y, np.zeros(len(y)), color=AZUL, height=0.62)
        self.m_p10 = ax.scatter(np.zeros(len(y)), y, marker="|", s=120, color=TEXTO, zorder=3)
        lim = self.esc.plazo + 30
        ax.axvline(lim, color=CRITICO, lw=1, ls="--")
        ax.set_yticks(y, nombres); ax.invert_yaxis(); ax.set_xlim(0, 3650)
        ax = self.ax_tend
        ax.set_title("Indicadores de condición (relativos al primer año)", loc="left", fontsize=9, color=TEXTO)
        ax.set_xlabel("años de servicio", color=TEXTO2); ax.set_ylabel("× referencia", color=TEXTO2)
        nom = {"vib_p90": "Vibración p90", "temp_reductor_C": "Temp. reductor",
               "retardo_km_ms": "Retardo contactores", "t_apertura_s": "Tiempo apertura"}
        self.l_ind = {k: ax.plot([], [], lw=1.6, color=c, label=nom[k])[0]
                      for k, c in zip(nom, (AZUL, NARANJA, AGUA, VIOLETA))}
        ax.legend(frameon=False, fontsize=7, loc="upper left", ncols=2)
        ax = self.ax_disp
        ax.set_title("Disponibilidad acumulada", loc="left", fontsize=9, color=TEXTO)
        ax.set_xlabel("años de servicio", color=TEXTO2); ax.set_ylabel("%", color=TEXTO2)
        (self.l_disp,) = ax.plot([], [], color=AZUL, lw=2)
        ax.set_ylim(80, 100.5)

    def nuevo_ciclo(self, c):
        anios = c.dias / 365
        for m, b, k in zip(MECANISMOS, self.b_salud, range(len(MECANISMOS))):
            s = 1 - c.danio_est[m]
            b.set_width(s)
            b.set_color(OK if s > 0.5 else AVISO if s > 0.2 else CRITICO)
        self.m_real.set_offsets(np.c_[[1 - min(c.danio[m], 1) for m in MECANISMOS], np.arange(len(MECANISMOS))])
        lim = self.esc.plazo + 30
        for m, b in zip(MECANISMOS, self.b_rul):
            b.set_width(min(c.rul_dias[m], 3650))
            b.set_color(CRITICO if c.rul_p10_dias[m] <= lim else AZUL)
        self.m_p10.set_offsets(np.c_[[min(c.rul_p10_dias[m], 3650) for m in MECANISMOS], np.arange(len(MECANISMOS))])
        self.hist_t.append(anios)
        self.hist_disp.append(100 * c.disponibilidad)
        for k in self.hist_ind:
            self.hist_ind[k].append(c.indicadores[k])
            if len(self.hist_ind[k]) == 37 or (k not in self.ref_ind and len(self.hist_ind[k]) < 37):
                self.ref_ind[k] = float(np.mean(self.hist_ind[k][:37]))
            h = np.asarray(self.hist_ind[k], float)
            cs = np.cumsum(np.r_[0.0, h])
            idx = np.arange(1, len(h) + 1)
            ini = np.maximum(idx - 5, 0)
            ys = (cs[idx] - cs[ini]) / (idx - ini) / self.ref_ind[k]   # media móvil causal (sin caída en bordes)
            self.l_ind[k].set_data(self.hist_t, ys)
        self.ax_tend.set_xlim(0, max(1.0, anios * 1.05)); self.ax_tend.set_ylim(0.8, max(2.0, self.ax_tend.get_ylim()[1]))
        top = max(max((l.get_ydata()[-1] if len(l.get_ydata()) else 1) for l in self.l_ind.values()) * 1.1, 2.0)
        self.ax_tend.set_ylim(0.8, top)
        self.l_disp.set_data(self.hist_t, self.hist_disp)
        self.ax_disp.set_xlim(0, max(1.0, anios * 1.05))
        self.ax_disp.set_ylim(min(80, min(self.hist_disp) - 2), 100.5)
        for tipo, m, txt in c.eventos:
            self.eventos.appendleft(f"[año {anios:4.1f}] {txt}")
        # viaje actual
        v = c.viaje
        self.ax_z.set_xlim(0, float(v["t"].iloc[-1]) + 0.5)
        zmin, zmax = float(v["x"].min()), float(v["x"].max())
        self.ax_z.set_ylim(zmin - 0.5, zmax + 0.5)
        self.l_zref.set_data(v["t"], v["x"]); self.l_z.set_data([], [])
        self.ax_z.legend(frameon=False, fontsize=7,
                         loc="lower right" if c.piso_destino > c.piso_origen else "upper right")
        med = c.medicion
        self.ax_i.set_xlim(0, float(v["t"].iloc[-1]) + 0.5)
        self.ax_i.set_ylim(0, max(5.0, float(np.nanmax(med["corriente_traccion_A"])) * 1.15))
        self.l_i.set_data([], [])
        self.c = c
        self.tz, self.zz = [], []
        self.fig.canvas.draw()   # dispara _capturar_fondo

    def cuadro(self, img, fase, t_fase, z, err_mm, t_puerta, saturada):
        c = self.c
        self.im.set_data(img)
        if fase == "viaje":
            self.tz.append(t_fase); self.zz.append(z)
            self.l_z.set_data(self.tz, self.zz)
            med = c.medicion[c.medicion["t"] <= t_fase]
            self.l_i.set_data(med["t"], med["corriente_traccion_A"])
        anios = c.dias / 365
        fase_txt = {"cierre": "CIERRE DE PUERTAS", "viaje": "MARCHA", "apertura": "APERTURA DE PUERTAS",
                    "espera": "PUERTA ABIERTA"}[fase]
        if c.estado_servicio != "EN SERVICIO" and fase == "espera":
            fase_txt = c.estado_servicio
        lineas = [
            f"Día {c.dias:6.0f}  (año {anios:4.1f})   ciclo {c.n:4d}   {self.esc.vpc:,.0f} viajes reales por ciclo animado".replace(",", "."),
            f"Estado: {fase_txt:<22} Piso {c.piso_origen} → {c.piso_destino}   carga {c.carga_kg:5.0f} kg   "
            f"z = {z:5.2f} m   error MuJoCo vs modelo {err_mm:5.1f} mm",
            f"Puerta: fricción rodillos {c.friccion_puerta_N:5.1f} N, kt {c.kt_puerta:.3f} N·m/A, "
            f"tiempo de apertura medido en MuJoCo {(f'{t_puerta:4.2f} s' if t_puerta > 0 else '—')}{'  (motor saturado)' if saturada else ''}",
            f"Disponibilidad {100*c.disponibilidad:6.2f} %   preventivas {c.contadores['preventivas']}   "
            f"correctivas {c.contadores['correctivas']}   fallos evitados {c.contadores['fallos_evitados']}   "
            f"pedidos {c.contadores['pedidos']}",
            "Eventos recientes:"] + [f"  {e}" for e in list(self.eventos)[:4]]
        self.txt.set_text("\n".join(lineas))
        cv = self.fig.canvas
        cv.restore_region(self.fondo)
        for art in (self.im, self.l_z, self.l_i, self.txt):
            art.axes.draw_artist(art)
        cv.blit(self.fig.bbox)

    def rgb(self):
        return np.asarray(self.fig.canvas.buffer_rgba())[..., :3].copy()


# ------------------------------------------------------------------ bucle de simulación
def cuadros(esc, mundo, tablero, n_ciclos, acelerar, fps, resumen):
    dt_cuadro = acelerar / fps
    p = esc.p
    h = p["edificio.altura_piso"]
    for _ in range(n_ciclos):
        c = esc.siguiente()
        mundo.preparar_ciclo(c)
        mundo.color_cabina(c.estado_servicio if c.estado_servicio != "EN SERVICIO" else "EN SERVICIO")
        tablero.nuevo_ciclo(c)
        z0 = c.piso_origen * h
        err_max, t_puerta, sat = 0.0, 0.0, False
        fases = [("cierre", c.cierre), ("viaje", c.viaje), ("apertura", c.apertura), ("espera", None)]
        for fase, serie in fases:
            dur = float(serie["t"].iloc[-1]) + (0.6 if fase != "viaje" else 0.3) if serie is not None else 1.2
            n_pasos = int(dur / mundo.dt)
            pasos_cuadro = max(1, int(dt_cuadro / mundo.dt))
            tt = np.arange(n_pasos) * mundo.dt
            m_car = p["cabina.masa_cabina"] + c.carga_kg
            f_parada = (m_car - p["cabina.masa_contrapeso"]) * 9.81   # sostén de la cabina parada (freno)
            ref = lambda col: np.interp(tt, serie["t"].to_numpy(), serie[col].to_numpy())
            if fase == "viaje":   # posición absoluta del modelo de tracción
                Z, V, F = ref("x"), ref("v"), ref("f_polea")
                XH = VH = FH = np.zeros(n_pasos)
            else:
                Z = np.full(n_pasos, z0 if fase == "cierre" else c.piso_destino * h)
                V, F = np.zeros(n_pasos), np.full(n_pasos, f_parada)
                if serie is not None:
                    XH, VH, FH = ref("x"), ref("v"), ref("fuerza")
                else:
                    XH, VH, FH = np.full(n_pasos, p["puertas.ancho_paso"] / 2), np.zeros(n_pasos), np.zeros(n_pasos)
            objetivo = 0.0 if fase == "cierre" else p["puertas.ancho_paso"] / 2
            t_fin_puerta = None
            for k in range(n_pasos):
                t = tt[k]
                z, v, xh_m, f, s = mundo.paso(Z[k], V[k], F[k], XH[k], VH[k], FH[k])
                sat |= s
                if fase == "viaje":
                    err_max = max(err_max, abs(z - Z[k]))
                elif fase in ("cierre", "apertura") and t_fin_puerta is None and t > 0.2 and abs(xh_m - objetivo) < 0.004:
                    t_fin_puerta = t
                if k % pasos_cuadro == 0:
                    tablero.cuadro(mundo.imagen(), fase, t, z, 1000 * abs(z - Z[k]), t_puerta, sat)
                    yield
            if fase == "apertura":
                t_puerta = t_fin_puerta if t_fin_puerta is not None else dur
        resumen.append({"ciclo": c.n, "dias": round(c.dias, 1), "piso_origen": c.piso_origen,
                        "piso_destino": c.piso_destino, "carga_kg": round(c.carga_kg, 1),
                        "error_max_mm": round(1000 * err_max, 2), "t_apertura_mujoco_s": round(t_puerta, 3),
                        "t_apertura_modelo_s": round(float(c.apertura["t"].iloc[-1]), 3),
                        "puerta_saturada": bool(sat), "disponibilidad": round(c.disponibilidad, 5),
                        **{f"D_{m[:3]}": round(c.danio[m], 3) for m in MECANISMOS},
                        **{f"Dest_{m[:3]}": round(c.danio_est[m], 3) for m in MECANISMOS},
                        "eventos": "; ".join(e[2] for e in c.eventos)})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--anios", type=float, default=10.0)
    ap.add_argument("--acelerar", type=float, default=6.0, help="veces tiempo real dentro de cada ciclo")
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--semilla", type=int, default=7)
    ap.add_argument("--edad-inicial", type=float, default=0.0, help="años de servicio antes de empezar a animar")
    ap.add_argument("--video", help="ruta .mp4 (o .gif) para grabar en lugar de mostrar la ventana")
    ap.add_argument("--sin-3d", action="store_true", help="prueba del tablero sin MuJoCo")
    ap.add_argument("--camara", choices=list(CAMARAS), help="cámara del modelo (por defecto: libre siguiendo la cabina)")
    a = ap.parse_args()
    if a.video:
        matplotlib.use("Agg")
    esc = Escenario(semilla=a.semilla, edad_inicial_anios=a.edad_inicial)
    n_ciclos = int(a.anios * 365 * esc.vpd / esc.vpc)
    try:
        mundo = Mundo2D(esc.p) if a.sin_3d else Mundo3D(esc.p, camara=a.camara)
    except ImportError:
        sys.exit("Falta MuJoCo: ejecute  py -m pip install mujoco  (o use --sin-3d para probar el tablero)")
    mundo.colocar(0.0)
    tablero = Tablero(esc)
    resumen = []
    gen = cuadros(esc, mundo, tablero, n_ciclos, a.acelerar, a.fps, resumen)
    t0 = time.time()
    if a.video:
        import imageio.v2 as imageio
        ruta = Path(a.video)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        kw = {"fps": a.fps, "codec": "libx264", "quality": 7, "macro_block_size": 1} if ruta.suffix == ".mp4" else {"duration": 1 / a.fps}
        n = 0
        with imageio.get_writer(ruta, **kw) as w:
            for _ in gen:
                w.append_data(tablero.rgb())
                n += 1
                if n % 200 == 0:
                    print(f"{n} cuadros, ciclo {resumen[-1]['ciclo'] if resumen else 0}/{n_ciclos}, "
                          f"{time.time()-t0:.0f} s", flush=True)
        print(f"Video: {ruta.resolve()}  ({n} cuadros)")
    else:
        plt = tablero.plt
        plt.show(block=False)
        tablero.fig.canvas.draw()
        periodo = 1.0 / a.fps
        for _ in gen:
            t_c = time.time()
            tablero.fig.canvas.flush_events()
            if not plt.fignum_exists(tablero.fig.number):
                break
            time.sleep(max(0.0, periodo - (time.time() - t_c)))
    if resumen:
        salida = (Path(a.video).with_suffix(".json") if a.video else Path("results") / "B26_resumen_ultima_ejecucion.json")
        salida.parent.mkdir(parents=True, exist_ok=True)
        err = [r["error_max_mm"] for r in resumen]
        dt_p = [r["t_apertura_mujoco_s"] - r["t_apertura_modelo_s"] for r in resumen]
        info = {"etiqueta_evidencia": "demostración visual con modelos de escenario (no es resultado de campaña)",
                "motor": "MuJoCo" if not a.sin_3d else "sin 3D (prueba)", "argumentos": vars(a),
                "ciclos": len(resumen), "viajes_por_ciclo": esc.vpc,
                "r2_estimador_danio_B24_prueba": {k: round(v, 3) for k, v in esc.est.r2.items()},
                "error_seguimiento_mm": {"max": max(err), "mediana": float(np.median(err))},
                "diferencia_tiempo_apertura_mujoco_menos_modelo_s": {"min": min(dt_p), "max": max(dt_p)},
                "ciclos_con_puerta_saturada": int(sum(r["puerta_saturada"] for r in resumen)),
                "final": resumen[-1]}
        salida.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
        import csv
        with open(salida.with_name(salida.stem + "_ciclos.csv"), "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=list(resumen[0]))
            wr.writeheader(); wr.writerows(resumen)
        print(f"Resumen: {salida.resolve()}")


if __name__ == "__main__":
    main()
