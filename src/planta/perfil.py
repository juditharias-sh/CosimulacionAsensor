"""Perfil de movimiento con jerk limitado (7 tramos), evaluado analíticamente.

Se usa para el viaje de la cabina y para el recorrido de las hojas de puerta.
La evaluación es exacta en cualquier instante (no depende del paso de
integración), lo que permite estudiar la convergencia del resto del modelo
por separado (guía §3.5).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Perfil:
    tramos: list  # [(duracion, jerk)]
    estados: list  # estado (x, v, a) al inicio de cada tramo
    duracion: float
    v_crucero: float
    distancia: float
    signo: float

    def evaluar(self, t: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        t = np.clip(np.asarray(t, dtype=float), 0.0, self.duracion)
        x = np.empty_like(t)
        v = np.empty_like(t)
        a = np.empty_like(t)
        t0 = 0.0
        limites = np.cumsum([d for d, _ in self.tramos])
        idx = np.searchsorted(limites, t, side="right")
        idx = np.minimum(idx, len(self.tramos) - 1)
        inicios = np.concatenate([[0.0], limites[:-1]])
        for k in range(len(self.tramos)):
            m = idx == k
            if not np.any(m):
                continue
            tau = t[m] - inicios[k]
            j = self.tramos[k][1]
            x0, v0, a0 = self.estados[k]
            a[m] = a0 + j * tau
            v[m] = v0 + a0 * tau + 0.5 * j * tau**2
            x[m] = x0 + v0 * tau + 0.5 * a0 * tau**2 + j * tau**3 / 6.0
        del t0
        s = self.signo
        return s * x, s * v, s * a


def _tramos_aceleracion(v: float, a: float, j: float):
    tj = a / j
    ta = v / a - tj
    if ta < 0:  # no se alcanza a_max: perfil triangular en aceleración
        a = np.sqrt(v * j)
        tj = a / j
        ta = 0.0
    return [(tj, j), (ta, 0.0), (tj, -j)]


def _integrar(tramos):
    estados, x, v, a = [], 0.0, 0.0, 0.0
    for d, j in tramos:
        estados.append((x, v, a))
        x += v * d + 0.5 * a * d**2 + j * d**3 / 6.0
        v += a * d + 0.5 * j * d**2
        a += j * d
    return estados, (x, v, a)


def construir(distancia: float, v_max: float, a_max: float, j_max: float) -> Perfil:
    """Perfil de reposo a reposo para recorrer |distancia| (signo = sentido)."""
    signo = 1.0 if distancia >= 0 else -1.0
    d = abs(distancia)
    if d == 0:
        return Perfil([(0.0, 0.0)], [(0.0, 0.0, 0.0)], 0.0, 0.0, 0.0, signo)

    def plan(v):
        acc = _tramos_aceleracion(v, a_max, j_max)
        dec = [(dur, -jj) for dur, jj in acc]
        _, (xa, _, _) = _integrar(acc)
        return acc, dec, xa

    v = v_max
    acc, dec, xa = plan(v)
    if 2 * xa > d:  # no se alcanza la velocidad nominal: bisección sobre v
        lo, hi = 1e-6, v_max
        for _ in range(80):
            v = 0.5 * (lo + hi)
            acc, dec, xa = plan(v)
            if 2 * xa > d:
                hi = v
            else:
                lo = v
        v = lo
        acc, dec, xa = plan(v)
    tc = max(0.0, (d - 2 * xa) / v)
    tramos = [t for t in acc + [(tc, 0.0)] + dec if t[0] > 0]
    estados, _ = _integrar(tramos)
    duracion = float(sum(dd for dd, _ in tramos))
    return Perfil(tramos, estados, duracion, v, d, signo)
