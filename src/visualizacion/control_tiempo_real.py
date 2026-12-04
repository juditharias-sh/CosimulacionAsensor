"""Control de la planta 3D en tiempo real (sin dependencia de MuJoCo: se prueba con tests/test_visualizacion.py).

* Accionamiento: variador de la máquina de tracción. Solo mueve la cabina si el contactor del sentido está
  confirmado (lo decide quien llama: PLC + FluidSIM). Planifica el perfil de jerk limitado del modelo de
  tracción (src/planta/perfil.py) y aplica el freno mecánico al nivelar o si cae el contactor. Fuerza = prealimentación (inercia equivalente + desbalance + fricción) + PD.
* OperadorPuertas: motor del operador con referencia de posición a velocidad nominal; la fuerza real queda
  limitada en MuJoCo por la constante de par degradada (si el motor está gastado, la puerta tarda más).
  Con obstáculo en el umbral la hoja no cierra más allá de él (cortina de luz → xObstaculo).
* PLCEmulado: máquina de estados mínima equivalente a B23 para ensayar la planta 3D sin CODESYS
  (--sin-plc). NO sustituye la lógica del PLC en la integración: solo para demostración y pruebas.
"""
from __future__ import annotations

import math

import numpy as np

from src.planta import perfil

G = 9.81
ESTADOS = ["INICIALIZACION", "REPOSO", "APERTURA", "PUERTA_ABIERTA", "CIERRE", "PREPARACION_VIAJE",
           "MARCHA", "LLEGADA", "FALLO", "MANTENIMIENTO"]


def _sat(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


class Accionamiento:
    def __init__(self, p, carga_kg=0.0):
        self.v_max = p["perfil_viaje.velocidad_nominal"]
        self.a_max = p["perfil_viaje.aceleracion_max"]
        self.j_perfil = p["perfil_viaje.jerk_max"]
        r = p["traccion.radio_polea"]
        j_polea = p["traccion.inercia_polea"] + p["traccion.inercia_motor"] * p["traccion.relacion_reductor"] ** 2
        self.m_cab, self.m_cw = p["cabina.masa_cabina"], p["cabina.masa_contrapeso"]
        self.j_eq_lineal = j_polea / r ** 2
        self.fric = p["cabina.friccion_guias"]
        self.fijar_carga(carga_kg)
        self.kp, self.kd = 4.0e5, 6.0e4
        self.estado = "PARADO"
        self.z_cmd = self.v_cmd = self.a_cmd = 0.0
        self.destino = None

    def fijar_carga(self, carga_kg):
        m_car = self.m_cab + carga_kg
        self.m_eq = m_car + self.m_cw + self.j_eq_lineal
        self.desbalance = (m_car - self.m_cw) * G

    def paso(self, dt, z, v, destino_z, habilitado):
        """→ (fuerza N sobre la cabina, freno_aplicado). `habilitado` = orden del PLC Y contactor confirmado.

        Al arrancar se planifica el perfil de jerk limitado de src/planta/perfil.py (el mismo del modelo de
        tracción) desde la posición real hasta el destino; luego se sigue con prealimentación + PD."""
        if not habilitado or destino_z is None:
            self.estado = "PARADO"                # caída del contactor o fin de orden: freno inmediato
            self.v_cmd = self.a_cmd = 0.0
            self.z_cmd = z
            return 0.0, True
        if self.estado == "PARADO":
            if abs(destino_z - z) < 0.003:
                return 0.0, True                  # ya nivelado
            self.perfil = perfil.construir(destino_z - z, self.v_max, self.a_max, self.j_perfil)
            self.z0, self.t_viaje, self.estado = z, 0.0, "MARCHA"
            self._lim = [float(x) for x in np.cumsum([d for d, _ in self.perfil.tramos])]
        if self.estado == "MARCHA":
            self.t_viaje += dt
            x, vv, aa = self._evaluar(min(self.t_viaje, self.perfil.duracion))
            self.z_cmd, self.v_cmd, self.a_cmd = self.z0 + x, vv, aa
            if self.t_viaje >= self.perfil.duracion:
                self.estado, self.z_cmd, self.v_cmd, self.a_cmd = "NIVELANDO", destino_z, 0.0, 0.0
        if self.estado == "NIVELANDO" and abs(destino_z - z) < 0.002 and abs(v) < 0.005:
            self.estado = "PARADO"
            return 0.0, True
        sv = 0.0 if abs(self.v_cmd) < 1e-4 else math.copysign(1.0, self.v_cmd)
        f = (self.m_eq * self.a_cmd + self.desbalance + self.fric * sv
             + self.kp * (self.z_cmd - z) + self.kd * (self.v_cmd - v))
        return _sat(f, -40000.0, 40000.0), False


    def _evaluar(self, t):
        """Evaluación escalar del perfil (la versión vectorial de perfil.py es lenta paso a paso)."""
        import bisect
        k = min(bisect.bisect_right(self._lim, t), len(self._lim) - 1)
        tau = t - (self._lim[k - 1] if k > 0 else 0.0)
        j = self.perfil.tramos[k][1]
        x0, v0, a0 = self.perfil.estados[k]
        s = self.perfil.signo
        return (s * (x0 + v0 * tau + 0.5 * a0 * tau ** 2 + j * tau ** 3 / 6.0),
                s * (v0 + a0 * tau + 0.5 * j * tau ** 2), s * (a0 + j * tau))


class OperadorPuertas:
    def __init__(self, p):
        self.carrera = p["puertas.ancho_paso"] / 2
        self.v_abrir = self.carrera / max(p["puertas.tiempo_apertura"] - 0.35, 0.5)
        self.v_cerrar = self.carrera / max(p["puertas.tiempo_cierre"] - 0.35, 0.5)
        self.fric_nom = p["puertas.friccion_rodillos"]
        self.x_obst = 0.10                         # m de apertura por hoja donde queda el obstáculo
        self.x_ref = self.carrera

    def paso(self, dt, x, v, abrir, cerrar, obstaculo):
        """→ fuerza total sobre las dos hojas (N, positiva = abrir)."""
        if abrir and not cerrar:
            self.x_ref = min(self.carrera, self.x_ref + self.v_abrir * dt)
            vr = self.v_abrir if self.x_ref < self.carrera else 0.0
        elif cerrar:
            lim = self.x_obst if obstaculo else 0.0
            self.x_ref = max(lim, self.x_ref - self.v_cerrar * dt)
            vr = -self.v_cerrar if self.x_ref > lim else 0.0
        else:
            vr = 0.0
        ff = self.fric_nom * (1 if vr > 0 else -1 if vr < 0 else 0)
        return 2 * (ff / 2 + 4000 * (self.x_ref - x) + 300 * (vr - v))


def sensores(z, v, x_puerta, p, obstaculo, cerrando):
    h, carrera = p["edificio.altura_piso"], p["puertas.ancho_paso"] / 2
    piso = round(z / h)
    return {
        "GVL_Planta.rPosCabina": z,
        "GVL_Planta.rVelCabina": v,
        "GVL_Planta.xEnZonaPuerta": abs(z - piso * h) < 0.05,
        "GVL_Planta.xPuertaAbiertaFC": x_puerta >= 0.985 * carrera,
        "GVL_Planta.xPuertaCerradaFC": x_puerta <= 0.004,
        "GVL_Planta.xObstaculo": bool(obstaculo and x_puerta > 0.004),   # cortina de luz en el umbral
    }


class PLCEmulado:
    """Coordinador mínimo para demostrar la planta 3D sin CODESYS. Interfaz de variables igual a la del PLC."""

    def __init__(self, p, n_pisos=6):
        self.h, self.n = p["edificio.altura_piso"], n_pisos
        self.estado, self.t_estado = 4, 0.0        # arranca cerrando puertas
        self.destino, self.piso = 0, 0
        self.solicitud = [False] * n_pisos
        self.reintentos, self.alarmas = 0, 0
        self.viajes = self.ciclos_puerta = 0
        self.sube = True

    def ciclo(self, dt, s):
        z, v = s["GVL_Planta.rPosCabina"], s["GVL_Planta.rVelCabina"]
        self.piso = int(round(z / self.h))
        self.t_estado += dt
        e, nuevo = self.estado, None
        if e == 1:                                 # REPOSO
            if self.solicitud[self.piso]:
                self.solicitud[self.piso] = False
                nuevo = 2
            else:
                cand = [k for k in range(self.n) if self.solicitud[k]]
                if cand:
                    self.destino = min(cand, key=lambda k: abs(k - self.piso))
                    nuevo = 4
        elif e == 2:                               # APERTURA
            if s["GVL_Planta.xPuertaAbiertaFC"]:
                nuevo = 3
            elif self.t_estado > 6.0:
                self.alarmas |= 1; nuevo = 8
        elif e == 3:                               # PUERTA_ABIERTA
            if self.solicitud[self.piso]:
                self.solicitud[self.piso] = False; self.t_estado = 0.0
            if self.t_estado > 4.0:
                nuevo = 4
        elif e == 4:                               # CIERRE
            if s["GVL_Planta.xObstaculo"]:
                self.reintentos += 1
                nuevo = 2 if self.reintentos <= 3 else 8
                if nuevo == 8:
                    self.alarmas |= 2
            elif s["GVL_Planta.xPuertaCerradaFC"]:
                self.reintentos = 0; self.ciclos_puerta += 1
                cand = [k for k in range(self.n) if self.solicitud[k] and k != self.piso]
                if cand:
                    self.destino = min(cand, key=lambda k: abs(k - self.piso)); nuevo = 5
                else:
                    nuevo = 1
            elif self.t_estado > 6.0:
                self.alarmas |= 1; nuevo = 8
        elif e == 5:                               # PREPARACION_VIAJE
            if not s["GVL_Planta.xPuertaCerradaFC"]:
                nuevo = 4
            elif self.t_estado > 0.2:
                nuevo, self.sube = 6, self.destino * self.h > z
        elif e == 6:                               # MARCHA
            if abs(z - self.destino * self.h) < 0.01 and abs(v) < 0.005:
                nuevo = 7
            elif self.t_estado > 30:
                self.alarmas |= 4; nuevo = 8
        elif e == 7:                               # LLEGADA
            self.viajes += 1
            self.solicitud[self.destino] = False
            nuevo = 2
        elif e == 8:                               # FALLO: espera Reconocer
            pass
        if nuevo is not None:
            self.estado, self.t_estado = nuevo, 0.0
        e = self.estado
        return {
            "GVL_Ordenes.xOrdenSubir": e == 6 and self.sube,
            "GVL_Ordenes.xOrdenBajar": e == 6 and not self.sube,
            "GVL_Ordenes.xOrdenAbrir": e == 2,
            "GVL_Ordenes.xOrdenCerrar": e == 4,
            "GVL_Ordenes.iPisoDestino": self.destino,
            "GVL_Ordenes.iEstado": e,
            "GVL_HMI.dwAlarmas": self.alarmas,
            "GVL_HMI.iPisoActual": self.piso,
            "GVL_HMI.udiViajes": self.viajes,
            "GVL_HMI.udiCiclosPuerta": self.ciclos_puerta,
            "GVL_HMI.aSolicitud": list(self.solicitud),
        }

    def reconocer(self):
        if self.estado == 8:
            self.alarmas, self.reintentos = 0, 0
            self.estado, self.t_estado = 4, 0.0
