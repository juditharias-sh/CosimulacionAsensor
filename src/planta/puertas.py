"""Modelo reducido del operador de puertas (motor DC con reducción y correa).

Fidelidad: cinemática prescrita (perfil con jerk limitado) y dinámica inversa para
obtener fuerza, par y corriente del motor DC. La degradación modifica la
fricción de rodillos (P-03), la constante de par del motor (P-01) y el tiempo de
ciclo por elongación de la correa (P-02). El contacto de enclavamiento (P-04)
se modela como probabilidad de apertura espuria por ciclo (lo consume el PLC/
FluidSIM; el monitor solo ve la parada resultante).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import perfil as perfil_mod


@dataclass
class ResultadoPuerta:
    serie: pd.DataFrame
    resumen: dict


class ModeloPuertas:
    def __init__(self, p: dict):
        self.p = p

    def simular_movimiento(self, abrir: bool, dt: float = 0.005, degr=None,
                           obstaculo_en_s: float | None = None) -> ResultadoPuerta:
        p = self.p
        carrera = p["puertas.ancho_paso"] / 2.0  # apertura central
        t_nom = p["puertas.tiempo_apertura"] if abrir else p["puertas.tiempo_cierre"]
        f_fric = p["puertas.friccion_rodillos"]
        kt = p["puertas.motor_kt"]
        factor_t = 1.0
        if degr is not None:
            f_fric *= 1.0 + degr.efecto("P03_rodillos", "aumento_friccion") * min(degr.danio("P03_rodillos"), 1.2)
            kt *= 1.0 - degr.efecto("P01_motor_puerta", "perdida_kt") * min(degr.danio("P01_motor_puerta"), 1.0)
            factor_t += degr.efecto("P02_correa", "aumento_tiempo_ciclo") * min(degr.danio("P02_correa"), 1.2)

        # velocidad pico tal que el perfil dure aproximadamente t_nom
        v_pico = 1.6 * carrera / t_nom
        prf = perfil_mod.construir(carrera if abrir else -carrera, v_pico, 4 * v_pico / t_nom, 40 * v_pico / t_nom**2)
        duracion = prf.duracion * factor_t
        n = int(np.ceil(duracion / dt)) + 1
        t = np.linspace(0.0, duracion, n)
        x, v, a = prf.evaluar(t / factor_t)
        v = v / factor_t
        a = a / factor_t**2
        if not abrir:
            x = x + carrera

        obstaculo = np.zeros_like(t, dtype=bool)
        if obstaculo_en_s is not None and not abrir:
            obstaculo = t >= obstaculo_en_s
            idx = np.argmax(obstaculo) if obstaculo.any() else None
            if idx is not None:  # la hoja se detiene en el obstáculo
                x[idx:] = x[idx]
                v[idx:] = 0.0
                a[idx:] = 0.0

        m = p["puertas.masa_hojas"]
        f = m * a + f_fric * np.sign(v)
        r_p = p["puertas.radio_polea_operador"]
        red = p["puertas.reduccion_operador"]
        par = f * r_p / red / 0.8  # eficiencia de transmisión 0.8 (supuesto)
        corriente = par / kt
        tension = p["puertas.tension_operador"]
        potencia = np.abs(corriente) * tension

        serie = pd.DataFrame({"t": t, "x": x, "v": v, "a": a, "fuerza": f,
                              "corriente": corriente, "potencia": potencia,
                              "obstaculo": obstaculo})
        resumen = {
            "abrir": abrir, "duracion_s": float(duracion), "friccion_N": f_fric, "kt": kt,
            "corriente_rms_A": float(np.sqrt(np.mean(corriente**2))),
            "corriente_pico_A": float(np.max(np.abs(corriente))),
            "E_kWh": float(np.trapezoid(potencia, t)) / 3.6e6,
            "obstaculo": bool(obstaculo.any()),
        }
        return ResultadoPuerta(serie, resumen)

    def apertura_espuria(self, degr, rng: np.random.Generator) -> bool:
        """¿Se abre la cadena de seguridad por el contacto de enclavamiento en este ciclo?"""
        if degr is None:
            return False
        d = min(degr.danio("P04_contacto_enclavamiento"), 1.2)
        p0 = degr.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_base")
        p1 = degr.efecto("P04_contacto_enclavamiento", "prob_apertura_espuria_max")
        return bool(rng.random() < p0 + (p1 - p0) * d**2)
