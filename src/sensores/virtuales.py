"""Sensores externos virtuales (no invasivos).

Cada sensor recibe magnitudes de la planta y devuelve lo que mediría un
instrumento montado por fuera: con ganancia/offset, ruido, resolución,
muestreo y estado de calidad. El estado verdadero de daño NO se expone; solo
influye en la física o en la síntesis de la firma (amplitudes), como ocurriría
en el equipo real.

Supuestos declarados:
- Corriente de tracción: pinza en la acometida del variador. La corriente se
  estima desde la potencia de red con tensión y factor de potencia supuestos
  (guía §3.4: la energía derivada es "energía estimada").
- Vibración de carcasa: RMS en banda sintetizado como suma de una componente de
  rotación, una de engrane (crece con daño T01) y una de defecto de rodamiento
  (crece con T03), más ruido. No es una simulación espectral.
- Temperatura superficial del reductor: primer orden respecto a pérdidas.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

CALIDAD_OK, CALIDAD_CONGELADO, CALIDAD_PERDIDA, CALIDAD_SATURADO = "ok", "congelado", "perdida", "saturado"


@dataclass
class EspecSensor:
    periodo_s: float
    ruido_sd: float
    resolucion: float
    rango: tuple
    error_ganancia: float = 0.0
    offset: float = 0.0


ESPECS = {
    "corriente_traccion": EspecSensor(0.05, 0.05, 0.01, (0.0, 60.0), error_ganancia=0.01),
    "vibracion_carcasa": EspecSensor(0.05, 0.03, 0.001, (0.0, 50.0)),
    "temp_reductor": EspecSensor(1.0, 0.2, 0.1, (-10.0, 120.0)),
    "corriente_operador": EspecSensor(0.05, 0.02, 0.01, (0.0, 10.0), error_ganancia=0.01),
}


def _instrumentar(senal: np.ndarray, esp: EspecSensor, rng: np.random.Generator):
    y = senal * (1.0 + esp.error_ganancia * rng.normal()) + esp.offset
    y = y + rng.normal(0.0, esp.ruido_sd, size=y.shape)
    y = np.round(y / esp.resolucion) * esp.resolucion
    saturado = (y < esp.rango[0]) | (y > esp.rango[1])
    y = np.clip(y, *esp.rango)
    calidad = np.where(saturado, CALIDAD_SATURADO, CALIDAD_OK).astype(object)
    return y, calidad


def _remuestrear(t: np.ndarray, y: np.ndarray, periodo: float):
    ts = np.arange(t[0], t[-1] + 1e-12, periodo)
    return ts, np.interp(ts, t, y)


def medir_viaje(serie: pd.DataFrame, p: dict, degr, rng: np.random.Generator,
                fp: float = 0.85) -> pd.DataFrame:
    """Mediciones externas de un viaje de tracción a 20 Hz."""
    t = serie["t"].to_numpy()
    v_linea = p["traccion.tension_linea"]
    i_linea = np.abs(serie["p_red"].to_numpy()) / (np.sqrt(3) * v_linea * fp)
    if degr is not None:  # desbalance por devanado: la pinza en una fase ve más corriente
        i_linea *= 1.0 + degr.efecto("T04_devanado", "desbalance_corriente") * min(degr.danio("T04_devanado"), 1.0)

    w = np.abs(serie["omega_motor"].to_numpy())
    w_n = 2 * np.pi * p["traccion.frecuencia_red"] / p["traccion.pares_polos"]
    carga = np.abs(serie["t_motor"].to_numpy()) / max(np.max(np.abs(serie["t_motor"])), 1e-9)
    d_gear = min(degr.danio("T01_engranajes"), 1.2) if degr else 0.0
    d_brg = min(degr.danio("T03_rodamientos"), 1.2) if degr else 0.0
    k_gear = degr.efecto("T01_engranajes", "vibracion_engrane") if degr else 0.0
    k_brg = degr.efecto("T03_rodamientos", "vibracion_defecto") if degr else 0.0
    vib = (0.4 * w / w_n + (0.15 + k_gear * d_gear**2) * carga * w / w_n
           + k_brg * d_brg**1.5 * w / w_n)

    ts, i_s = _remuestrear(t, i_linea, ESPECS["corriente_traccion"].periodo_s)
    _, vib_s = _remuestrear(t, vib, ESPECS["vibracion_carcasa"].periodo_s)
    i_m, q_i = _instrumentar(i_s, ESPECS["corriente_traccion"], rng)
    v_m, q_v = _instrumentar(vib_s, ESPECS["vibracion_carcasa"], rng)
    # evento óptico: cabina en movimiento (umbral de velocidad), con pérdida ocasional
    _, vel_s = _remuestrear(t, np.abs(serie["v"].to_numpy()), 0.05)
    optico = vel_s > 0.05
    return pd.DataFrame({"t": ts, "corriente_traccion_A": i_m, "q_corriente": q_i,
                         "vibracion_rms": v_m, "q_vibracion": q_v, "optico_viaje": optico})


def medir_puerta(serie: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    t = serie["t"].to_numpy()
    ts, i_s = _remuestrear(t, np.abs(serie["corriente"].to_numpy()), ESPECS["corriente_operador"].periodo_s)
    i_m, q = _instrumentar(i_s, ESPECS["corriente_operador"], rng)
    _, vel = _remuestrear(t, np.abs(serie["v"].to_numpy()), 0.05)
    return pd.DataFrame({"t": ts, "corriente_operador_A": i_m, "q_corriente": q,
                         "optico_puerta": vel > 0.01})


class TermicoReductor:
    """Temperatura superficial del cárter: primer orden respecto a pérdidas."""

    def __init__(self, t_amb: float = 22.0, r_th: float = 0.05, tau_s: float = 1800.0):
        self.t_amb, self.r_th, self.tau = t_amb, r_th, tau_s
        self.temp = t_amb

    def avanzar(self, perdidas_W: float, dt_s: float, degr=None) -> float:
        extra = 0.0
        if degr is not None:
            extra = degr.efecto("T02_aceite", "aumento_temperatura") * min(degr.danio("T02_aceite"), 1.2)
        t_eq = self.t_amb + self.r_th * perdidas_W + extra
        self.temp += (t_eq - self.temp) * (1.0 - np.exp(-dt_s / self.tau))
        return self.temp


def inyectar_fallo_canal(y: np.ndarray, calidad: np.ndarray, tipo: str, inicio: int, fin: int):
    """Pérdida o congelamiento del canal entre índices [inicio, fin) para pruebas de calidad."""
    y = y.copy()
    calidad = calidad.copy()
    if tipo == CALIDAD_CONGELADO:
        y[inicio:fin] = y[inicio - 1] if inicio > 0 else y[0]
        calidad[inicio:fin] = CALIDAD_OK  # un dato congelado se ve "bien": debe detectarlo el monitor
    elif tipo == CALIDAD_PERDIDA:
        y[inicio:fin] = np.nan
        calidad[inicio:fin] = CALIDAD_PERDIDA
    return y, calidad


def detectar_congelado(y: np.ndarray, ventana: int, tolerancia: float = 0.0) -> np.ndarray:
    """Marca muestras donde la señal no varió en `ventana` muestras consecutivas."""
    marca = np.zeros_like(y, dtype=bool)
    for k in range(ventana, len(y)):
        seg = y[k - ventana:k + 1]
        if np.all(np.isfinite(seg)) and np.ptp(seg) <= tolerancia:
            marca[k] = True
    return marca
