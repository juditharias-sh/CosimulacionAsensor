"""Indicadores de gestión de la HMI administrativa (OE3), sin interfaz gráfica.

Completa la HMI con los indicadores que pide el objetivo 3:
  * energía estimada (sesión y proyección diaria),
  * disponibilidad (en la sesión observada y de referencia en el escenario Monte Carlo B29),
  * incertidumbre del pronóstico (vida remanente P10–P50–P90 por mecanismo),
  * aprovisionamiento (cuándo pedir el repuesto, con el plazo de 90 días),
  * intervenciones de mantenimiento (próximas sustituciones recomendadas y entradas a modo mantenimiento).

Todo es de SOLO LECTURA y se calcula con lo que la HMI ya lee del PLC (contadores de viajes, ciclos y
maniobras; estado) más los supuestos declarados en config/ y los resultados guardados de B22, B24 y B29.
Nada de esto es una medición de un ascensor real (ver D-24 en docs/DECISIONES.md).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
Z10 = 1.2816  # cuantil normal del 10 %/90 %

# Estados del PLC en los que el ascensor NO presta servicio (D-24)
ESTADOS_NO_DISPONIBLE = {8, 9}  # FALLO, MANTENIMIENTO

NOMBRES = {
    "T01_engranajes": "Engranajes del reductor", "T02_aceite": "Aceite del reductor",
    "T03_rodamientos": "Rodamientos", "T04_devanado": "Devanado del motor", "T05_contactores": "Contactores de marcha",
    "P01_motor_puerta": "Motor del operador", "P02_correa": "Correa de puertas", "P03_rodillos": "Rodillos y guías",
    "P04_contacto_enclavamiento": "Contacto de enclavamiento",
}


def _ultima(patron: str) -> Path | None:
    carpetas = sorted((RAIZ / "results").glob(patron))
    return carpetas[-1] if carpetas else None


# ------------------------------------------------------------------ energía
def cargar_energia(ruta_b22: Path | None = None, ruta_caso: Path | None = None) -> dict:
    """Energía de red del motor por viaje (media de los casos de B22) y potencia auxiliar (supuesto).

    Se usa la energía del motor sola (E_red_motor_kWh) porque los auxiliares se suman aparte durante todo el
    tiempo; así no se cuentan dos veces durante los viajes (corrección B33).
    """
    carpeta = ruta_b22 or _ultima("B22_verificacion_planta_*")
    e_viaje = None
    if carpeta and (carpeta / "casos_traccion.csv").exists():
        with (carpeta / "casos_traccion.csv").open(encoding="utf-8") as f:
            vals = [float(r["E_red_motor_kWh"]) for r in csv.DictReader(f)]
        e_viaje = sum(vals) / len(vals) if vals else None
    caso = yaml.safe_load((ruta_caso or RAIZ / "config" / "parametros_caso.yaml").read_text(encoding="utf-8"))
    p_aux = float(caso["traccion"]["potencia_auxiliar"]["valor"]) / 1000.0
    vpd = float(caso["uso"]["viajes_dia"]["valor"])
    return {"kwh_viaje": e_viaje, "kw_aux": p_aux, "viajes_dia": vpd,
            "fuente": f"B22 ({carpeta.name})" if carpeta else "sin B22"}


def energia(cfg: dict, viajes_sesion: float, horas_sesion: float) -> dict:
    """Energía estimada en la sesión y proyección diaria con el uso supuesto del caso."""
    if cfg.get("kwh_viaje") is None:
        return {"sesion_kwh": None, "dia_kwh": None, "traccion_dia_kwh": None, "aux_dia_kwh": None}
    trac_dia = cfg["viajes_dia"] * cfg["kwh_viaje"]
    aux_dia = cfg["kw_aux"] * 24.0
    return {"sesion_kwh": viajes_sesion * cfg["kwh_viaje"] + cfg["kw_aux"] * horas_sesion,
            "dia_kwh": trac_dia + aux_dia, "traccion_dia_kwh": trac_dia, "aux_dia_kwh": aux_dia}


# ------------------------------------------------------------------ disponibilidad
class Disponibilidad:
    """Fracción del tiempo observado en que el ascensor presta servicio (no FALLO / MANTENIMIENTO).

    Rev. 2026-12-07 (D07): el tiempo sin observación (enlace caído o muestra caducada) no se imputa a ningún
    estado; se acumula en t_sin_obs y se informa la cobertura temporal = observado / (observado + sin observar).
    """

    def __init__(self):
        self.t_total = 0.0
        self.t_fuera = 0.0
        self.t_sin_obs = 0.0

    def sin_observacion(self, dt_s: float):
        if dt_s > 0:
            self.t_sin_obs += dt_s

    @property
    def cobertura(self):
        tot = self.t_total + self.t_sin_obs
        return None if tot <= 0 else self.t_total / tot

    def actualizar(self, estado, dt_s: float, cadena_ok=True):
        if estado is None or dt_s <= 0:
            return
        self.t_total += dt_s
        if int(estado) in ESTADOS_NO_DISPONIBLE or cadena_ok is False:
            self.t_fuera += dt_s

    @property
    def valor(self):
        return None if self.t_total <= 0 else 1.0 - self.t_fuera / self.t_total


# ------------------------------------------------------------------ calidad del dato (D07)
CADUCIDAD_S = 2.0   # una muestra más vieja que esto no se pinta como vigente


def calidad_muestra(datos: dict, ahora: float, caducidad_s: float = CADUCIDAD_S) -> str:
    """'ausente' sin datos; 'caducado' si la última lectura del cliente (marca _t, reloj monótono) es vieja;
    'valido' en otro caso. No revisa la marca de tiempo del servidor OPC UA (pendiente)."""
    if not datos:
        return "ausente"
    t = datos.get("_t")
    if t is None or ahora - float(t) > caducidad_s:
        return "caducado"
    return "valido"


def estado_alarmas(habilitadas, activas) -> str:
    """'sin_dato' si falta cualquiera de las dos palabras de alarma; nunca se convierte un dato ausente en sano."""
    if habilitadas is None or activas is None:
        return "sin_dato"
    return "sin_alarmas" if not int(habilitadas) and not int(activas) else "alarmas"


class ContadorSesion:
    """Viajes de la sesión a partir de un contador del PLC que puede reiniciarse (D07).

    Si el contador baja, se conserva lo contado hasta ese momento y se sigue sumando desde el nuevo valor;
    así la energía acumulada de la sesión no disminuye."""

    def __init__(self):
        self.base = None
        self.ultimo = None
        self.acumulado = 0.0
        self.reinicios = 0

    def actualizar(self, valor) -> float:
        if valor is None:
            return self.total
        v = float(valor)
        if self.base is None:
            self.base = self.ultimo = v
        elif v < self.ultimo:
            self.acumulado += self.ultimo - self.base
            self.base = v
            self.reinicios += 1
        self.ultimo = v
        return self.total

    @property
    def total(self) -> float:
        return 0.0 if self.base is None else self.acumulado + self.ultimo - self.base


def cargar_referencia_b29(ruta: Path | None = None) -> list[dict]:
    """Disponibilidad, días de parada e intervenciones por política del Monte Carlo pareado (B29)."""
    carpeta = ruta or _ultima("B29_montecarlo_*")
    if not carpeta or not (carpeta / "resumen.csv").exists():
        return []
    filas = []
    with (carpeta / "resumen.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            h = float(r["horizonte_anios"])
            filas.append({"politica": r["politica"], "horizonte": int(h),
                          "disponibilidad": float(r["disponibilidad_media"]),
                          "parada_dias": float(r["parada_dias_media"]),
                          "fallas": float(r["fallas_media"]), "programadas": float(r["programadas_media"]),
                          "intervenciones_anio": (float(r["fallas_media"]) + float(r["programadas_media"])) / h,
                          "urgentes": float(r["compras_urgentes_media"]), "fuente": carpeta.name})
    return filas


# ------------------------------------------------------------------ pronóstico con incertidumbre
def cargar_politica(ruta: Path | None = None) -> dict:
    p = yaml.safe_load((ruta or RAIZ / "config" / "politicas.yaml").read_text(encoding="utf-8"))
    return {"plazo": float(p["costos"]["plazo_repuesto_dias"]),
            "margen": float(p["politicas"]["predictiva"]["margen_pedido_dias"]),
            "umbral_sust": float(p["politicas"]["predictiva"]["umbral_sustitucion_dias"]),
            "precio": {k: float(v) for k, v in p["costos"]["repuesto"].items()}}


def cargar_cobertura_b24(ruta: Path | None = None) -> dict:
    """Cobertura empírica del intervalo conformal del 80 % por mecanismo (B24, datos sintéticos)."""
    carpeta = ruta or _ultima("B24_nucleo_predictivo_*")
    out = {}
    if carpeta and (carpeta / "metricas_rul.csv").exists():
        with (carpeta / "metricas_rul.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["modelo"] == "bosque" and r["cobertura_80"]:
                    out[r["mecanismo"]] = float(r["cobertura_80"])
    return out


def pronostico(filas_vida: list[dict], mecanismos: dict, uso: dict, pol: dict,
               hoy: dt.date | None = None) -> list[dict]:
    """Vida remanente P10/P50/P90 (días) y decisión de pedido e intervención por mecanismo.

    Usa la misma regla que la política predictiva del Monte Carlo B29 (src/politicas/montecarlo.py):
      resto = 1 − D ; cv = sqrt(1 / (c · resto)) (dispersión del proceso gamma) ;
      P10 = resto · vida · (1 − 1,2816 cv) ; pedir si P10 ≤ plazo + margen ; sustituir si P10 ≤ umbral.
    Aquí D es la fracción de vida consumida estimada por conteo (modelo.vida_consumida), sin el error de
    los sensores; por eso el intervalo solo refleja la variabilidad del desgaste futuro.
    """
    hoy = hoy or dt.date.today()
    vpd = uso.get("viajes_dia", 400.0)
    tasa_dia = {"horas_motor": 0.8, "maniobras": vpd * uso.get("maniobras_por_viaje", 2.0),
                "ciclos_puerta": vpd * uso.get("ciclos_puerta_por_viaje", 1.0)}
    out = []
    for f in filas_vida:
        m = mecanismos[f["mecanismo"]]
        vida_d = float(m["vida_media"]) / tasa_dia[f["reloj"]]
        c = float(m["regularidad"])
        D = f["fraccion"]
        resto = max(1.0 - D, 0.0)
        if resto <= 0:
            p10 = p50 = p90 = 0.0
        else:
            cv = math.sqrt(1.0 / (c * max(resto, 0.02)))
            p50 = resto * vida_d
            p10 = p50 * max(1.0 - Z10 * cv, 0.05)
            p90 = p50 * (1.0 + Z10 * cv)
        dias_pedido = p10 - (pol["plazo"] + pol["margen"])
        dias_interv = p10 - pol["umbral_sust"]
        if p10 <= pol["umbral_sust"]:
            accion, nivel = "Sustituir ya (repuesto debe estar en bodega)", 3
        elif dias_pedido <= 0:
            accion, nivel = "Pedir repuesto ahora", 2
        elif dias_pedido <= 180:
            accion, nivel = "Preparar pedido", 1
        else:
            accion, nivel = "Sin acción", 0
        out.append({"mecanismo": f["mecanismo"], "nombre": NOMBRES.get(f["mecanismo"], f["mecanismo"]),
                    "conjunto": f["conjunto"], "danio": D, "p10_d": p10, "p50_d": p50, "p90_d": p90,
                    "fecha_pedido": hoy + dt.timedelta(days=max(dias_pedido, 0.0)),
                    "fecha_intervencion": hoy + dt.timedelta(days=max(dias_interv, 0.0)),
                    "accion": accion, "nivel": nivel, "precio": pol["precio"].get(f["mecanismo"])})
    return out


# ------------------------------------------------------------------ registro de sustituciones (B33)
RUTA_SUSTITUCIONES = RAIZ / "data" / "registro_sustituciones.json"


def cargar_sustituciones(ruta: Path | None = None) -> list[dict]:
    ruta = ruta or RUTA_SUSTITUCIONES
    if not ruta.exists():
        return []
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return []


def ultima_sustitucion(registro: list[dict]) -> dict:
    """{mecanismo: exposición total cuando se cambió} con la última sustitución de cada mecanismo."""
    out = {}
    for ev in registro:
        out[ev["mecanismo"]] = float(ev["exposicion_total"])
    return out


SUPUESTO_RESTAURACION = "sustitucion_perfecta"  # la pieza nueva empieza con daño 0; no modela reparación parcial


def registrar_sustitucion(mecanismo: str, exposicion_total: float, usuario: str = "", ruta: Path | None = None,
                          ahora: dt.datetime | None = None) -> dict:
    """Agrega una sustitución de UN mecanismo al registro local (no escribe en el PLC).

    usuario: texto leído de GVL_HMI.sUsuarioActivo (sesión de la WebVisu); la HMI administrativa no autentica
    por su cuenta. tipo: siempre sustitución completa bajo el supuesto de restauración perfecta."""
    ruta = ruta or RUTA_SUSTITUCIONES
    registro = cargar_sustituciones(ruta)
    ev = {"fecha": (ahora or dt.datetime.now()).isoformat(timespec="seconds"), "mecanismo": mecanismo,
          "nombre": NOMBRES.get(mecanismo, mecanismo), "exposicion_total": round(float(exposicion_total), 3),
          "usuario": usuario, "usuario_fuente": "texto de sesion WebVisu (no autenticado por la HMI)",
          "tipo": "sustitucion", "supuesto_restauracion": SUPUESTO_RESTAURACION}
    registro.append(ev)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8")
    return ev


def proximas_intervenciones(pron: list[dict], n: int = 5) -> list[dict]:
    return sorted(pron, key=lambda r: r["fecha_intervencion"])[:n]
