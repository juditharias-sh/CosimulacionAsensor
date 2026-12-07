"""Modelo reducido del conjunto de tracción (guía §3.1).

Fidelidad elegida: aproximación de par y eficiencia (no modelo electromagnético
de inducción). Reproduce fuerzas, pares, velocidades, potencia y energía por
viaje en función de carga, sentido y degradación. NO reproduce armónicos de
corriente ni la firma espectral de defectos: esas señales de diagnóstico se
sintetizan aparte en src/sensores/virtuales.py (y así se declara en el escrito).

Convención de signos: eje vertical hacia arriba positivo para la cabina.
  F_polea > 0 : la polea debe tirar de la cabina hacia arriba.
  P_mec   > 0 : el motor entrega potencia (motorización).
  P_mec   < 0 : la carga arrastra al motor (generación).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import perfil as perfil_mod

G = 9.81


@dataclass
class ResultadoViaje:
    serie: pd.DataFrame
    resumen: dict


class ModeloTraccion:
    def __init__(self, p: dict):
        self.p = p

    # ---------------------------------------------------------------- utilidades
    def posicion_piso(self, piso: int) -> float:
        return piso * self.p["edificio.altura_piso"]

    def _eficiencias(self, degr) -> tuple[float, float]:
        eta_g = self.p["traccion.eficiencia_reductor"]
        eta_m = self.p["traccion.eficiencia_motor"]
        if degr is not None:
            eta_g -= degr.efecto("T01_engranajes", "perdida_eficiencia") * min(degr.danio("T01_engranajes"), 1.0)
            eta_g -= degr.efecto("T02_aceite", "perdida_eficiencia") * min(degr.danio("T02_aceite"), 1.0)
            eta_m -= degr.efecto("T04_devanado", "perdida_eficiencia_motor") * min(degr.danio("T04_devanado"), 1.0)
        return max(eta_g, 0.3), max(eta_m, 0.3)

    # ---------------------------------------------------------------- simulación
    def simular_viaje(self, piso_origen: int, piso_destino: int, carga_kg: float,
                      dt: float = 0.01, degr=None, t_espera: float = 0.0) -> ResultadoViaje:
        p = self.p
        d = self.posicion_piso(piso_destino) - self.posicion_piso(piso_origen)
        prf = perfil_mod.construir(d, p["perfil_viaje.velocidad_nominal"],
                                   p["perfil_viaje.aceleracion_max"], p["perfil_viaje.jerk_max"])
        n = int(np.ceil(prf.duracion / dt)) + 1
        t = np.linspace(0.0, prf.duracion, n)
        x, v, a = prf.evaluar(t)
        x = x + self.posicion_piso(piso_origen)

        r = p["traccion.radio_polea"] / p["traccion.suspension"]
        i = p["traccion.relacion_reductor"]
        m_car = p["cabina.masa_cabina"] + carga_kg
        m_cw = p["cabina.masa_contrapeso"]
        j_eq_lineal = (p["traccion.inercia_polea"] + p["traccion.inercia_motor"] * i**2) / r**2
        eta_g, eta_m = self._eficiencias(degr)

        # Fuerza en la periferia de la polea (lado cabina menos lado contrapeso)
        f_fric = p["cabina.friccion_guias"] * np.sign(v)
        f_grav = (m_car - m_cw) * G
        f_inercia = (m_car + m_cw + j_eq_lineal) * a
        f_polea = f_grav + f_inercia + f_fric

        omega_polea = v / r
        omega_motor = omega_polea * i
        t_polea = f_polea * r
        p_polea = t_polea * omega_polea  # potencia mecánica en la polea

        # Flujo de potencia a través del reductor según su sentido
        motoriza = p_polea >= 0
        p_mec_motor = np.where(motoriza, p_polea / eta_g, p_polea * eta_g)
        with np.errstate(divide="ignore", invalid="ignore"):
            t_motor = np.where(np.abs(omega_motor) > 1e-9, p_mec_motor / omega_motor, 0.0)

        # Pérdidas del motor: fracción fija + cuadrática con la carga (supuesto)
        p_n = p["traccion.potencia_motor"]
        perd_nom = p_n * (1.0 / eta_m - 1.0)
        en_marcha = np.abs(v) > 1e-6
        perd_motor = np.where(en_marcha, perd_nom * (0.3 + 0.7 * (p_mec_motor / p_n) ** 2), 0.0)
        p_elec_motor = p_mec_motor + perd_motor  # entrada eléctrica al motor (negativa si genera)

        eta_d = p["traccion.eficiencia_variador"]
        regen = bool(p["traccion.regenerativo"])
        p_red_motor = np.where(p_elec_motor >= 0, p_elec_motor / eta_d,
                               p_elec_motor * eta_d if regen else 0.0)
        p_aux = np.full_like(t, p["traccion.potencia_auxiliar"])
        p_red = p_red_motor + p_aux
        p_resistencia = np.where((p_elec_motor < 0) & (not regen), -p_elec_motor, 0.0)

        serie = pd.DataFrame({
            "t": t, "x": x, "v": v, "a": a, "f_polea": f_polea, "t_polea": t_polea,
            "omega_motor": omega_motor, "t_motor": t_motor, "p_polea": p_polea,
            "p_mec_motor": p_mec_motor, "p_elec_motor": p_elec_motor,
            "p_red": p_red, "p_resistencia_frenado": p_resistencia,
        })

        e = lambda col: float(np.trapezoid(serie[col].clip(lower=0), t)) / 3.6e6  # kWh
        e_pot = (m_car - m_cw) * G * d / 3.6e6
        resumen = {
            "piso_origen": piso_origen, "piso_destino": piso_destino, "carga_kg": carga_kg,
            "distancia_m": d, "duracion_s": prf.duracion, "v_crucero": prf.v_crucero * prf.signo,
            "eta_reductor": eta_g, "eta_motor": eta_m,
            "E_red_kWh": e("p_red"),
            "E_red_motor_kWh": float(np.trapezoid(p_red_motor, t)) / 3.6e6,
            "E_aux_kWh": float(np.trapezoid(p_aux, t)) / 3.6e6,
            "E_mec_polea_kWh": float(np.trapezoid(p_polea, t)) / 3.6e6,
            "E_potencial_kWh": e_pot,
            "E_friccion_guias_kWh": p["cabina.friccion_guias"] * abs(d) / 3.6e6,
            "E_frenado_disipada_kWh": e("p_resistencia_frenado"),
            "par_motor_max_Nm": float(np.max(np.abs(t_motor))),
            "potencia_red_max_W": float(np.max(p_red)),
            "rpm_motor_max": float(np.max(np.abs(omega_motor)) * 60 / (2 * np.pi)),
        }
        return ResultadoViaje(serie, resumen)
