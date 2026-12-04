"""Escenario de la simulación animada 3D (B26): reutiliza los modelos y resultados del proyecto.

No depende del motor 3D, así que se puede probar sin MuJoCo. Cada "ciclo" de la animación es:
  cierre de puertas -> viaje entre pisos -> apertura -> espera,
simulado con la física reducida (src/planta), y representa `viajes_por_ciclo` viajes reales para el
desgaste (compresión de tiempo, igual que el paso de 4 000 viajes de la campaña B24).

Por ciclo se calculan, como en src/pronostico/flota.py:
  * observables externos (corriente de tracción, vibración p90, temperatura del reductor, duración,
    corriente y tiempo de puerta, retardo de cierre de contactores, paradas espurias);
  * daño estimado D̂ por mecanismo con un estimador calibrado sobre la campaña B24 (solo observables y
    edad de la instancia; el daño verdadero solo se usa para mostrar el error);
  * RUL = (1 - D̂) · vida media (modelo "daño estimado + proceso gamma", el mejor en B24);
  * política "predictiva con inventario" demostrativa sobre el RUL conservador (vida p10): 1 repuesto en
    almacén para piezas de vida media < 6 años (se repone al usarlo); para las demás, pedido cuando
    RUL_p10 ≤ plazo + 30 d; sustitución programada cuando RUL_p10 ≤ 30 d o D̂ ≥ 0,8 con repuesto
    disponible; correctivo si el componente falla antes.

Etiqueta de evidencia: demostración visual con modelos de escenario. NO sustituye la campaña Monte Carlo
pareada del OE4.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from src.planta import parametros
from src.planta.degradacion import EstadoDegradacion, cargar_config
from src.planta.puertas import ModeloPuertas
from src.planta.traccion import ModeloTraccion
from src.pronostico import modelos
from src.sensores import virtuales

RAIZ = Path(__file__).resolve().parents[2]
MECANISMOS = ["T01_engranajes", "T02_aceite", "T03_rodamientos", "T04_devanado", "T05_contactores",
              "P01_motor_puerta", "P02_correa", "P03_rodillos", "P04_contacto_enclavamiento"]
NOMBRE_CORTO = {"T01_engranajes": "T01 Engranajes", "T02_aceite": "T02 Aceite",
                "T03_rodamientos": "T03 Rodamientos", "T04_devanado": "T04 Devanado",
                "T05_contactores": "T05 Contactores", "P01_motor_puerta": "P01 Motor puerta",
                "P02_correa": "P02 Correa", "P03_rodillos": "P03 Rodillos",
                "P04_contacto_enclavamiento": "P04 Contacto encl."}


def _carpeta_b24() -> Path:
    cands = sorted((RAIZ / "results").glob("B24_nucleo_predictivo_*/datos/flota.csv.gz"))
    if not cands:
        raise FileNotFoundError("No se encontró results/B24_nucleo_predictivo_*/datos/flota.csv.gz")
    return cands[-1].parent


class EstimadorDanio:
    """Regresión cuadrática por mecanismo: D ≈ f(observables suavizados del conjunto, edad).
    Se ajusta con las unidades de entrenamiento de B24 (0–29) y se valida en las de prueba (30–39)."""

    def __init__(self):
        carpeta = _carpeta_b24()
        tabla = pd.read_csv(carpeta / "flota.csv.gz")
        ev = pd.read_csv(carpeta / "eventos.csv")
        vidas = (ev["viajes_fin"] - ev["viajes_inicio"]).groupby(ev["mecanismo"])
        self.vida_viajes = vidas.mean().to_dict()
        self.vida_p10 = vidas.quantile(0.10).to_dict()   # para decisiones conservadoras (como el aviso p10 de B24)
        t = modelos.suavizar(tabla)
        self.coef, self.r2, self.escala = {}, {}, {}
        for mec in MECANISMOS:
            cols = [f"s_{c}" for c in modelos.OBS_CONJUNTO[mec[0]]]
            inst = t[f"verdad_instancia_{mec}"]
            edad = t["viajes"] - t.groupby(["unidad", inst])["viajes"].transform("min")
            X = t[cols].to_numpy()
            mu, sd = X.mean(0), X.std(0) + 1e-9
            self.escala[mec] = (cols, mu, sd)
            Z = self._base((X - mu) / sd, edad.to_numpy() / self.vida_viajes[mec])
            y = np.clip(t[f"verdad_danio_{mec}"].to_numpy(), 0, 1)
            ent = t["unidad"].to_numpy() < 30
            c, *_ = np.linalg.lstsq(Z[ent], y[ent], rcond=None)
            yp = np.clip(Z[~ent] @ c, 0, 1)
            self.coef[mec] = c
            self.r2[mec] = float(1 - np.sum((yp - y[~ent]) ** 2) / np.sum((y[~ent] - y[~ent].mean()) ** 2))

    @staticmethod
    def _base(Zs, edad_rel):
        edad_rel = np.atleast_1d(edad_rel).reshape(-1, 1)
        Zs = np.atleast_2d(Zs)
        return np.hstack([np.ones((len(Zs), 1)), Zs, Zs ** 2, edad_rel, edad_rel ** 2])

    def estimar(self, mec, s_obs: dict, edad_viajes: float) -> float:
        cols, mu, sd = self.escala[mec]
        x = (np.array([s_obs[c] for c in cols]) - mu) / sd
        return float(np.clip(self._base(x, edad_viajes / self.vida_viajes[mec]) @ self.coef[mec], 0, 1)[0])


@dataclass
class Ciclo:
    n: int
    piso_origen: int
    piso_destino: int
    carga_kg: float
    cierre: pd.DataFrame            # referencia de puerta (x de una hoja respecto a cerrada, m)
    viaje: pd.DataFrame             # serie de tracción (t, x, v, a, f_polea, t_motor, p_red...)
    apertura: pd.DataFrame
    medicion: pd.DataFrame          # sensores virtuales del viaje (corriente, vibración)
    friccion_puerta_N: float
    kt_puerta: float
    dias: float
    indicadores: dict
    danio: dict
    danio_est: dict
    rul_dias: dict
    rul_p10_dias: dict
    eventos: list = field(default_factory=list)
    estado_servicio: str = "EN SERVICIO"
    disponibilidad: float = 1.0
    contadores: dict = field(default_factory=dict)


class Escenario:
    def __init__(self, semilla: int = 7, viajes_por_ciclo: float = 4000.0, edad_inicial_anios: float = 0.0):
        self.p, _ = parametros.cargar()
        self.trac, self.puer = ModeloTraccion(self.p), ModeloPuertas(self.p)
        self.degr = EstadoDegradacion(cargar_config(), semilla=semilla)
        self.rng = np.random.default_rng(np.random.SeedSequence([semilla, 26]))
        self.est = EstimadorDanio()
        self.vpc = viajes_por_ciclo
        self.vpd = self.p["uso.viajes_dia"]
        self.plazo = self.p["logistica.plazo_repuesto"]
        self.termico = virtuales.TermicoReductor()
        self.piso = 0
        self.n = 0
        self.viajes = 0.0
        self.inicio_inst = {m: 0.0 for m in MECANISMOS}
        self.hist = {c: [] for c in modelos.OBSERVABLES}
        self.pedidos = {}           # mecanismo -> día de llegada del repuesto
        # política "predictiva con inventario" (D-02): 1 repuesto en almacén para piezas de vida media < 6 años
        self.stock_min = {m: int(self.est.vida_viajes[m] / self.vpd < 6 * 365) for m in MECANISMOS}
        self.almacen = dict(self.stock_min)
        self.horas_parado = 0.0
        self.cont = {"preventivas": 0, "correctivas": 0, "pedidos": 0, "fallos_evitados": 0}
        if edad_inicial_anios > 0:  # arrancar con un equipo ya usado, sin animar esos años
            n0 = int(edad_inicial_anios * 365 * self.vpd / self.vpc)
            for _ in range(n0):
                self._avanzar_desgaste(7.0)
            self.viajes = n0 * self.vpc

    # ------------------------------------------------------------------ física reducida del ciclo
    def _avanzar_desgaste(self, dur_viaje_s):
        self.degr.avanzar({"horas_motor": self.vpc * dur_viaje_s / 3600.0,
                           "maniobras": self.p["uso.maniobras_por_viaje"] * self.vpc,
                           "ciclos_puerta": self.p["uso.ciclos_puerta_por_viaje"] * self.vpc})

    def _observar(self, viaje_animado, med_animada):
        """Observables del paso, como en flota.py: mediana de 3 viajes (el animado + 2 sin animar)."""
        p, d, rng = self.p, self.degr, self.rng
        n_pisos, q = int(p["edificio.n_paradas"]), p["cabina.carga_nominal"]
        obs = []
        for k in range(3):
            if k == 0:
                r, m = viaje_animado, med_animada
            else:
                o, de = rng.choice(n_pisos, size=2, replace=False)
                r = self.trac.simular_viaje(int(o), int(de), float(np.clip(rng.gamma(1.5, 0.25 * q / 1.5), 0, q)),
                                            dt=0.02, degr=d)
                m = virtuales.medir_viaje(r.serie, p, d, rng)
            crucero = m["vibracion_rms"] > 0.6 * m["vibracion_rms"].max()
            obs.append((float(m.loc[crucero, "corriente_traccion_A"].median()),
                        float(m["vibracion_rms"].quantile(0.9)), r.resumen["duracion_s"],
                        float(r.serie["p_elec_motor"].abs().mean())))
        i_med, vib, dur, p_mec = np.median(np.array(obs), axis=0)
        temp = self.termico.avanzar(p_mec * (1 - viaje_animado.resumen["eta_reductor"]), 3600.0, d) + rng.normal(0, 0.3)
        pu = self.puer.simular_movimiento(True, dt=0.01, degr=d)
        mp = virtuales.medir_puerta(pu.serie, rng)
        dct = min(d.danio("T05_contactores"), 1.2)
        ret = d.efecto("T05_contactores", "retardo_cierre_base_s") + d.efecto("T05_contactores", "retardo_cierre_extra_s") * dct ** 2
        d4 = min(d.danio("P04_contacto_enclavamiento"), 1.2)
        p0 = d.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_base")
        p1 = d.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_max")
        return {"i_trac_crucero_A": i_med, "vib_p90": vib, "temp_reductor_C": temp, "dur_viaje_s": dur,
                "i_puerta_rms_A": float(np.sqrt(np.mean(mp["corriente_operador_A"] ** 2))),
                "t_apertura_s": float(mp["t"][mp["optico_puerta"]].max() - mp["t"][mp["optico_puerta"]].min()),
                "retardo_km_ms": 1000 * float(np.median(ret + rng.normal(0, 0.003, size=5))),
                "paradas_espurias": int(rng.poisson(self.vpc * (p0 + (p1 - p0) * d4 ** 2)))}

    def _suavizado(self, obs):
        for c, v in obs.items():
            self.hist[c].append(v)
        s = {f"s_{c}": float(np.median(self.hist[c][-modelos.VENTANA_SUAVIZADO:])) for c in obs}
        return s

    # ------------------------------------------------------------------ un ciclo de animación
    def siguiente(self) -> Ciclo:
        p, d, rng = self.p, self.degr, self.rng
        n_pisos, q = int(p["edificio.n_paradas"]), p["cabina.carga_nominal"]
        destino = int(rng.choice([k for k in range(n_pisos) if k != self.piso]))
        carga = float(np.clip(rng.gamma(1.5, 0.25 * q / 1.5), 0, q))
        cierre = self.puer.simular_movimiento(False, dt=0.01, degr=d)
        viaje = self.trac.simular_viaje(self.piso, destino, carga, dt=0.01, degr=d)
        med = virtuales.medir_viaje(viaje.serie, p, d, rng)
        apertura = self.puer.simular_movimiento(True, dt=0.01, degr=d)
        obs = self._observar(viaje, med)
        s = self._suavizado(obs)
        dias = self.viajes / self.vpd
        danio = {m: float(d.danio(m)) for m in MECANISMOS}
        d_est = {m: self.est.estimar(m, s, self.viajes - self.inicio_inst[m]) for m in MECANISMOS}
        rul = {m: max(0.0, (1 - d_est[m]) * self.est.vida_viajes[m] / self.vpd) for m in MECANISMOS}
        rul10 = {m: max(0.0, (1 - d_est[m]) * self.est.vida_p10[m] / self.vpd) for m in MECANISMOS}
        eventos, estado = self._politica(dias, d_est, rul10)
        ciclo = Ciclo(self.n, self.piso, destino, carga, cierre.serie, viaje.serie, apertura.serie, med,
                      cierre.resumen["friccion_N"], cierre.resumen["kt"], dias, obs, danio, d_est, rul, rul10,
                      eventos, estado, 1 - self.horas_parado / max(dias * 24, 1e-9), dict(self.cont))
        # --- desgaste del intervalo que representa este ciclo
        self._avanzar_desgaste(viaje.resumen["duracion_s"])
        self.viajes += self.vpc
        self.piso = destino
        self.n += 1
        return ciclo

    def _politica(self, dias, d_est, rul):
        eventos, estado = [], "EN SERVICIO"
        for m in MECANISMOS:
            if m in self.pedidos and dias >= self.pedidos[m]:
                self.almacen[m] += 1
                del self.pedidos[m]
                eventos.append(("llegada", m, f"Llega repuesto {NOMBRE_CORTO[m]}"))
            if self.degr.componentes[m].fallado or self.degr.danio(m) >= 1.0:
                espera_h = 8.0 if self.almacen[m] else self.plazo * 24 + 8.0
                self.horas_parado += espera_h
                self.cont["correctivas"] += 1
                eventos.append(("fallo", m, f"FALLO {NOMBRE_CORTO[m]}: correctivo, {espera_h:.0f} h parado"))
                self._sustituir(m)
                estado = "FALLO"
                continue
            if m not in self.pedidos and (self.almacen[m] < self.stock_min[m]
                                          or (rul[m] <= self.plazo + 30 and self.almacen[m] == 0)):
                self.pedidos[m] = dias + self.plazo
                self.cont["pedidos"] += 1
                eventos.append(("pedido", m, f"Pedido de repuesto {NOMBRE_CORTO[m]} (RUL≈{rul[m]:.0f} d)"))
            if (rul[m] <= 30 or d_est[m] >= 0.8) and self.almacen[m] > 0:
                self.horas_parado += 3.0
                self.cont["preventivas"] += 1
                if self.degr.danio(m) > 0.8:
                    self.cont["fallos_evitados"] += 1
                eventos.append(("preventivo", m, f"Sustitución programada {NOMBRE_CORTO[m]} (D={self.degr.danio(m):.2f})"))
                self._sustituir(m)
                if estado == "EN SERVICIO":
                    estado = "MANTENIMIENTO"
        return eventos, estado

    def _sustituir(self, m):
        self.degr.sustituir(m)
        if self.almacen[m]:
            self.almacen[m] -= 1
        self.inicio_inst[m] = self.viajes
        self.pedidos.pop(m, None)
