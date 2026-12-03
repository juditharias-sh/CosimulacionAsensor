"""Monitor de condición: indicadores de salud, detección de anomalías y modelos de RUL (guía §5).

Reglas que protegen la validez (guía §5.4 y §6.3):
  * Solo entran señales observables + edad de la instancia (la fecha de sustitución es un registro de
    mantenimiento, por tanto conocida). Las columnas `verdad_*` nunca entran a un modelo.
  * Todo es causal: cada fila usa únicamente el pasado de su propia unidad.
  * La referencia "sano" se toma del primer año de servicio de las unidades de entrenamiento.
  * La partición es por unidades completas (entrenamiento / prueba), nunca por filas.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

OBSERVABLES = ["i_trac_crucero_A", "vib_p90", "temp_reductor_C", "dur_viaje_s", "i_puerta_rms_A",
               "t_apertura_s", "retardo_km_ms", "paradas_espurias"]

# Indicador principal y sentido de cada mecanismo (para HI, alarma por mecanismo y tendencia)
INDICADOR = {
    "T01_engranajes": "vib_p90", "T02_aceite": "temp_reductor_C", "T03_rodamientos": "vib_p90",
    "T04_devanado": "i_trac_crucero_A", "T05_contactores": "retardo_km_ms",
    "P01_motor_puerta": "i_puerta_rms_A", "P02_correa": "t_apertura_s", "P03_rodillos": "i_puerta_rms_A",
    "P04_contacto_enclavamiento": "paradas_espurias",
}

OBS_CONJUNTO = {  # T = tracción, P = puertas
    "T": ["i_trac_crucero_A", "vib_p90", "temp_reductor_C", "dur_viaje_s", "retardo_km_ms"],
    "P": ["i_puerta_rms_A", "t_apertura_s", "paradas_espurias"],
}

VENTANA_SUAVIZADO = 9   # pasos (≈ 90 días con 4000 viajes/paso y 400 viajes/día)
VENTANA_TENDENCIA = 18  # pasos para la pendiente local


def suavizar(tabla: pd.DataFrame) -> pd.DataFrame:
    """Mediana móvil causal por unidad + pendiente local (por paso) de cada observable."""
    t = tabla.sort_values(["unidad", "paso"]).copy()
    g = t.groupby("unidad")
    for c in OBSERVABLES:
        t[f"s_{c}"] = g[c].transform(lambda x: x.rolling(VENTANA_SUAVIZADO, min_periods=1).median())
    g = t.groupby("unidad")
    for c in OBSERVABLES:
        s = f"s_{c}"
        t[f"d_{c}"] = g[s].transform(lambda x: (x - x.shift(VENTANA_TENDENCIA)) / VENTANA_TENDENCIA).fillna(0.0)
    return t


class ReferenciaSano:
    """Media y dispersión de cada observable suavizado en el periodo de referencia."""

    def __init__(self, pasos_referencia: int = 36):
        self.pasos = pasos_referencia

    def ajustar(self, t: pd.DataFrame):
        ref = t[t["paso"] < self.pasos]
        cols = [f"s_{c}" for c in OBSERVABLES]
        self.mu = ref[cols].mean()
        self.sd = ref[cols].std().replace(0, 1e-9)
        x = ((ref[cols] - self.mu) / self.sd).to_numpy()
        self.cov_inv = np.linalg.pinv(np.cov(x, rowvar=False))
        d2 = np.einsum("ij,jk,ik->i", x, self.cov_inv, x)
        self.umbral_d2 = float(np.quantile(d2, 0.995))
        return self

    def z(self, t: pd.DataFrame) -> pd.DataFrame:
        cols = [f"s_{c}" for c in OBSERVABLES]
        z = (t[cols] - self.mu) / self.sd
        z.columns = [f"z_{c}" for c in OBSERVABLES]
        return z

    def anomalia(self, t: pd.DataFrame) -> pd.Series:
        x = self.z(t).to_numpy()
        return pd.Series(np.einsum("ij,jk,ik->i", x, self.cov_inv, x), index=t.index)


def alarmas_por_mecanismo(t: pd.DataFrame, ref: ReferenciaSano, umbral_z: float = 4.0,
                          persistencia: int = 2) -> pd.DataFrame:
    """Alarma = indicador del mecanismo por encima de umbral_z durante `persistencia` pasos seguidos."""
    z = ref.z(t)
    out = pd.DataFrame(index=t.index)
    for mec, ind in INDICADOR.items():
        sobre = (z[f"z_{ind}"] > umbral_z).astype(int)
        corrida = sobre.groupby(t["unidad"]).transform(
            lambda x: x.rolling(persistencia, min_periods=persistencia).sum())
        out[mec] = corrida >= persistencia
    return out


# ------------------------------------------------------------------ modelos de RUL
class RULVidaTipica:
    """Línea base: vida media de entrenamiento menos edad de la instancia (sin señales)."""

    def ajustar(self, d: pd.DataFrame):
        vidas = d.groupby("trayectoria").apply(lambda x: (x["viajes_fin"] - x["viajes_inicio"]).iloc[0])
        self.vida = float(vidas.mean())
        return self

    def predecir(self, d: pd.DataFrame) -> np.ndarray:
        return np.maximum(self.vida - d["edad_viajes"].to_numpy(), 0.0)


class RULTendencia:
    """Extrapolación causal del indicador suavizado hasta el nivel típico de fallo (aprendido en
    entrenamiento). Si la tendencia no es creciente se usa la vida típica residual."""

    def __init__(self, indicador: str, viajes_por_paso: float):
        self.col = f"s_{indicador}"
        self.dcol = f"d_{indicador}"
        self.vpp = viajes_por_paso

    def ajustar(self, d: pd.DataFrame):
        ultimo = d.sort_values("viajes").groupby("trayectoria").tail(1)
        self.umbral = float(ultimo[self.col].median())
        self.base = RULVidaTipica().ajustar(d)
        return self

    def predecir(self, d: pd.DataFrame) -> np.ndarray:
        falta = self.umbral - d[self.col].to_numpy()
        pend = d[self.dcol].to_numpy()  # unidades del indicador por paso
        base = self.base.predecir(d)
        with np.errstate(divide="ignore", invalid="ignore"):
            rul = np.where(pend > 1e-9, falta / pend * self.vpp, base)
        rul = np.where(falta <= 0, 0.0, rul)
        return np.clip(rul, 0.0, 2.0 * self.base.vida)


class RULBosque:
    """Bosque aleatorio sobre observables suavizados, pendientes y edad; intervalo por dispersión de
    los árboles (cuantiles 10–90 %)."""

    def __init__(self, mecanismo: str, semilla: int = 0):
        obs = OBS_CONJUNTO[mecanismo[0]]  # solo señales del conjunto al que pertenece el mecanismo
        self.cols = [f"s_{c}" for c in obs] + [f"d_{c}" for c in obs] + ["edad_viajes"]
        self.margen = 0.0
        self.m = RandomForestRegressor(n_estimators=200, min_samples_leaf=5, max_features=0.5,
                                       n_jobs=-1, random_state=semilla)

    def ajustar(self, d: pd.DataFrame):
        self.m.fit(d[self.cols].to_numpy(), d["rul_viajes"].to_numpy())
        return self

    def calibrar(self, d_cal: pd.DataFrame, nivel: float = 0.8):
        """Calibración conformal (CQR, Romano et al. 2019) con unidades no usadas en el ajuste:
        ensancha el intervalo de árboles en el margen que da la cobertura nominal en calibración."""
        _, lo, hi = self.predecir(d_cal, intervalo=True, calibrado=False)
        y = d_cal["rul_viajes"].to_numpy()
        e = np.maximum(lo - y, y - hi)
        n = len(e)
        self.margen = float(np.quantile(e, min(1.0, nivel * (1 + 1 / n))))
        return self

    def predecir(self, d: pd.DataFrame, intervalo: bool = False, calibrado: bool = True):
        x = d[self.cols].to_numpy()
        if not intervalo:
            return self.m.predict(x)
        arboles = np.stack([a.predict(x) for a in self.m.estimators_])
        mg = self.margen if calibrado else 0.0
        lo = np.maximum(np.quantile(arboles, 0.1, 0) - mg, 0.0)
        return arboles.mean(0), lo, np.quantile(arboles, 0.9, 0) + mg

    def importancias(self) -> pd.Series:
        return pd.Series(self.m.feature_importances_, index=self.cols).sort_values(ascending=False)


class RULEstadoDanio:
    """Híbrido estado + proceso: un bosque estima el daño D a partir de los observables del conjunto
    (etiqueta de entrenamiento = daño simulado), y el RUL es el tiempo medio que el proceso gamma tarda
    en recorrer el daño restante: (1 - D̂) · vida media. Usa que el proceso tiene incrementos
    independientes, así que el RUL esperado solo depende del daño actual."""

    def __init__(self, mecanismo: str, semilla: int = 0):
        obs = OBS_CONJUNTO[mecanismo[0]]
        self.mec = mecanismo
        self.cols = [f"s_{c}" for c in obs] + [f"d_{c}" for c in obs] + ["edad_viajes"]
        self.m = RandomForestRegressor(n_estimators=200, min_samples_leaf=5, max_features=0.5,
                                       n_jobs=-1, random_state=semilla)

    def ajustar(self, d: pd.DataFrame):
        self.m.fit(d[self.cols].to_numpy(), np.clip(d[f"verdad_danio_{self.mec}"].to_numpy(), 0, 1))
        self.vida = RULVidaTipica().ajustar(d).vida
        return self

    def danio(self, d: pd.DataFrame) -> np.ndarray:
        return self.m.predict(d[self.cols].to_numpy())

    def predecir(self, d: pd.DataFrame) -> np.ndarray:
        return np.maximum(1.0 - self.danio(d), 0.0) * self.vida


def metricas(d: pd.DataFrame, pred: np.ndarray, viajes_dia: float, lo=None, hi=None) -> dict:
    err = (pred - d["rul_viajes"].to_numpy()) / viajes_dia  # días
    vida = (d["viajes_fin"] - d["viajes_inicio"]).to_numpy()
    frac = d["edad_viajes"].to_numpy() / vida
    m = {"n_filas": int(len(d)), "n_trayectorias": int(d["trayectoria"].nunique()),
         "MAE_dias": float(np.mean(np.abs(err))), "sesgo_dias": float(np.mean(err)),
         "RMSE_dias": float(np.sqrt(np.mean(err ** 2)))}
    for nombre, a, b in [("temprana", 0, 1 / 3), ("media", 1 / 3, 2 / 3), ("tardia", 2 / 3, 1.01)]:
        sel = (frac >= a) & (frac < b)
        m[f"MAE_{nombre}_dias"] = float(np.mean(np.abs(err[sel]))) if sel.any() else float("nan")
    # tramo final: últimos 180 días de vida, que es donde se decide la intervención
    fin = d["rul_viajes"].to_numpy() <= 180 * viajes_dia
    m["MAE_ult180d_dias"] = float(np.mean(np.abs(err[fin]))) if fin.any() else float("nan")
    if lo is not None:
        y = d["rul_viajes"].to_numpy()
        m["cobertura_80"] = float(np.mean((y >= lo) & (y <= hi)))
        m["ancho_medio_80_dias"] = float(np.mean(hi - lo) / viajes_dia)
    return m
