"""Lógica de la HMI administrativa (sin interfaz gráfica): variables, alarmas, vida consumida y fuente de demostración.

Separada de la ventana para poder probarla sin pantalla (tests/test_hmi_admin.py).
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]

# Variables que la HMI administrativa LEE del PLC (nunca escribe: R-04/R-11).
VARIABLES = {
    "GVL_Ordenes": ["iEstado", "iPisoDestino", "xOrdenSubir", "xOrdenBajar", "xOrdenAbrir", "xOrdenCerrar"],
    "GVL_Planta": ["rPosCabina", "rVelCabina", "xEnZonaPuerta", "xPuertaAbiertaFC", "xPuertaCerradaFC",
                   "xObstaculo", "xConfKMSubir", "xConfKMBajar", "xCadenaSeguridad"],
    "GVL_HMI": ["aSolicitud", "dwAlarmas", "dwAlarmasActivas", "iPisoActual", "udiViajes", "udiCiclosPuerta",
                "udiManiobrasKM", "xViolacionInvariante", "xModoMantenimiento", "xModoPrueba", "aRegistro",
                "udiIngresos", "sUsuarioActivo", "xSesionActiva", "aLlamadaSubir", "aLlamadaBajar"],
    "GVL_FS": ["bSalidasFS", "iEntradasFS"],
}

ESTADOS = ["INICIALIZACION", "REPOSO", "APERTURA", "PUERTA_ABIERTA", "CIERRE", "PREPARACION_VIAJE",
           "MARCHA", "LLEGADA", "FALLO", "MANTENIMIENTO"]
# Color por estado: verde = servicio normal, azul = movimiento, ámbar = puertas, rojo = fallo, violeta = mantenimiento
COLOR_ESTADO = {0: "#6b7280", 1: "#16a34a", 2: "#d97706", 3: "#d97706", 4: "#d97706", 5: "#2563eb",
                6: "#2563eb", 7: "#2563eb", 8: "#dc2626", 9: "#7c3aed"}

# Bits de GVL_HMI.dwAlarmas (PLC_PRG, sección 3)
ALARMAS = {
    0: "Puerta fuera de tiempo",
    1: "Finales de carrera de puerta contradictorios",
    2: "Dato de planta caducado",
    3: "Contactor sin confirmación",
    4: "Cadena de seguridad abierta en marcha",
    5: "Obstáculo persistente en la puerta",
    7: "Sobrerrecorrido de la cabina",
}

# Horas de motor por viaje: 0,8 h de motor/día con 400 viajes/día (D-13).
HORAS_MOTOR_DIA = 0.8


def nombre_estado(e) -> str:
    try:
        e = int(e)
    except (TypeError, ValueError):
        return "—"
    return ESTADOS[e] if 0 <= e < len(ESTADOS) else f"ESTADO {e}"


def decodificar_alarmas(palabra) -> list[str]:
    try:
        w = int(palabra)
    except (TypeError, ValueError):
        return []
    return [ALARMAS.get(b, f"Bit {b}") for b in range(32) if w >> b & 1]


def cargar_mecanismos(ruta: Path | None = None) -> dict:
    datos = yaml.safe_load((ruta or RAIZ / "config" / "degradacion.yaml").read_text(encoding="utf-8"))
    return datos["mecanismos"]


def cargar_uso(ruta: Path | None = None) -> dict:
    datos = yaml.safe_load((ruta or RAIZ / "config" / "parametros_caso.yaml").read_text(encoding="utf-8"))
    uso = datos.get("uso", {})
    return {k: float(v["valor"]) for k, v in uso.items() if isinstance(v, dict) and "valor" in v}


def vida_consumida(mecanismos: dict, uso: dict, edad_anios: float, viajes: float, ciclos_puerta: float,
                   maniobras: float, sustituciones: dict | None = None) -> list[dict]:
    """Fracción media de vida consumida por mecanismo (E[D] = exposición / vida media, proceso gamma B24).

    La exposición = la acumulada por la edad de la instalación (a la tasa de uso del caso) + lo contado por el
    PLC en esta sesión. Es una estimación por conteo, no el pronóstico de los modelos B24.
    `sustituciones` = {mecanismo: exposición total en el momento en que se cambió la pieza}; la vida
    consumida de ese mecanismo cuenta solo desde la sustitución (registro de la HMI administrativa).
    """
    sustituciones = sustituciones or {}
    vpd = uso.get("viajes_dia", 400.0)
    tasa_anual = {
        "horas_motor": HORAS_MOTOR_DIA * 365.0,
        "maniobras": vpd * uso.get("maniobras_por_viaje", 2.0) * 365.0,
        "ciclos_puerta": vpd * uso.get("ciclos_puerta_por_viaje", 1.0) * 365.0,
    }
    medido = {
        "horas_motor": viajes * HORAS_MOTOR_DIA / vpd,
        "maniobras": maniobras,
        "ciclos_puerta": ciclos_puerta,
    }
    filas = []
    for clave, m in mecanismos.items():
        reloj = m["reloj"]
        exp_total = edad_anios * tasa_anual[reloj] + medido[reloj]
        exp0 = float(sustituciones.get(clave, 0.0))
        exp = exp_total - exp0 if exp_total >= exp0 else exp_total
        frac = exp / float(m["vida_media"])
        resto = max(0.0, float(m["vida_media"]) - exp) / tasa_anual[reloj]
        filas.append({"mecanismo": clave, "conjunto": m["conjunto"], "reloj": reloj, "exposicion": exp,
                      "exposicion_total": exp_total, "sustituido": clave in sustituciones,
                      "fraccion": frac, "anios_restantes": resto})
    return filas


def color_vida(frac: float) -> str:
    return "#16a34a" if frac < 0.6 else "#d97706" if frac < 0.85 else "#dc2626"


class FuenteDemo:
    """Datos sintéticos para mostrar la HMI sin CODESYS (rotulados como demostración)."""
    nombre = "Demostración (datos sintéticos, sin PLC)"

    def __init__(self, n_pisos=6, altura=2.7):
        self.n, self.h, self.t = n_pisos, altura, 0.0
        self.viajes, self.ciclos = 0, 0
        self.registro = ["2026-12-06 12:00  Demo"] + [""] * 9

    def leer(self, dt: float) -> dict:
        self.t += dt
        ciclo = 20.0
        fase = (self.t % ciclo) / ciclo
        k = int(self.t // ciclo)
        origen, destino = (k * 2) % self.n, (k * 2 + 3) % self.n
        if fase < 0.15:
            est, z, v = 3, origen * self.h, 0.0
        elif fase < 0.3:
            est, z, v = 4, origen * self.h, 0.0
        elif fase < 0.8:
            s = (fase - 0.3) / 0.5
            z = origen * self.h + (destino - origen) * self.h * (1 - math.cos(math.pi * s)) / 2
            v = (destino - origen) * self.h * math.pi / 2 * math.sin(math.pi * s) / (0.5 * ciclo)
            est = 6
        else:
            est, z, v = 2, destino * self.h, 0.0
        self.viajes = k
        self.ciclos = k
        sub, baj = est == 6 and destino > origen, est == 6 and destino < origen
        sol = [False] * self.n
        if est != 3:
            sol[destino] = True
        return {
            "GVL_Ordenes.iEstado": est, "GVL_Ordenes.iPisoDestino": destino, "GVL_Ordenes.xOrdenSubir": sub,
            "GVL_Ordenes.xOrdenBajar": baj, "GVL_Ordenes.xOrdenAbrir": est == 2, "GVL_Ordenes.xOrdenCerrar": est == 4,
            "GVL_Planta.rPosCabina": z, "GVL_Planta.rVelCabina": v, "GVL_Planta.xEnZonaPuerta": est != 6,
            "GVL_Planta.xPuertaAbiertaFC": est == 3, "GVL_Planta.xPuertaCerradaFC": est in (5, 6, 7),
            "GVL_Planta.xObstaculo": False, "GVL_Planta.xConfKMSubir": sub, "GVL_Planta.xConfKMBajar": baj,
            "GVL_Planta.xCadenaSeguridad": True, "GVL_HMI.aSolicitud": sol, "GVL_HMI.dwAlarmas": 0,
            "GVL_HMI.dwAlarmasActivas": 0, "GVL_HMI.iPisoActual": round(z / self.h), "GVL_HMI.udiViajes": self.viajes,
            "GVL_HMI.udiCiclosPuerta": self.ciclos, "GVL_HMI.udiManiobrasKM": 2 * self.viajes,
            "GVL_HMI.xViolacionInvariante": False, "GVL_HMI.xModoMantenimiento": False, "GVL_HMI.xModoPrueba": False,
            "GVL_HMI.aRegistro": self.registro, "GVL_HMI.udiIngresos": 1, "GVL_HMI.sUsuarioActivo": "Demo",
            "GVL_HMI.xSesionActiva": True, "GVL_HMI.aLlamadaSubir": [False] * self.n,
            "GVL_HMI.aLlamadaBajar": [False] * self.n, "GVL_FS.bSalidasFS": int(sub) | int(baj) << 1,
            "GVL_FS.iEntradasFS": int(sub) | int(baj) << 1 | 4,
        }
