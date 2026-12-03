"""Generador de degradación (verdad del simulador).

Cada mecanismo acumula daño D (0 = nuevo, 1 = fin de vida funcional) con un
proceso gamma sobre su propio reloj de exposición. El estado verdadero solo se
usa para (a) modificar la física de la planta y (b) evaluar al monitor; nunca es
entrada del monitor (guía §3.3).

Flujos aleatorios separados por mecanismo y por instancia de componente, para
que una sustitución no desplace la secuencia de ruido de los demás (guía §9.4).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import zlib

import numpy as np
import yaml

RAIZ = Path(__file__).resolve().parents[2]
RUTA_DEFECTO = RAIZ / "config" / "degradacion.yaml"

RELOJES = ("horas_motor", "maniobras", "ciclos_puerta")


def cargar_config(ruta: str | Path = RUTA_DEFECTO) -> dict:
    return yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))


@dataclass
class Componente:
    mecanismo: str
    instancia: int
    danio: float = 0.0
    exposicion: float = 0.0
    fallado: bool = False
    exposicion_fallo: float | None = None


@dataclass
class EstadoDegradacion:
    config: dict
    semilla: int
    componentes: dict = field(default_factory=dict)
    _rngs: dict = field(default_factory=dict)

    def __post_init__(self):
        for nombre in self.config["mecanismos"]:
            self._instalar(nombre, instancia=0)

    # -- flujos aleatorios por (mecanismo, instancia)
    def _rng(self, nombre: str, instancia: int) -> np.random.Generator:
        clave = (nombre, instancia)
        if clave not in self._rngs:
            # crc32 (no hash()) para que la semilla sea estable entre ejecuciones
            ss = np.random.SeedSequence([self.semilla, zlib.crc32(nombre.encode()), instancia])
            self._rngs[clave] = np.random.default_rng(ss)
        return self._rngs[clave]

    def _instalar(self, nombre: str, instancia: int):
        self.componentes[nombre] = Componente(nombre, instancia)

    def avanzar(self, exposicion: dict, severidad: dict | None = None):
        """Incrementa el daño.

        exposicion: {'horas_motor': Δh, 'maniobras': Δn, 'ciclos_puerta': Δc}
        severidad:  {mecanismo: factor >= 0}; 1.0 = condición nominal.
        """
        severidad = severidad or {}
        for nombre, comp in self.componentes.items():
            p = self.config["mecanismos"][nombre]
            de = float(exposicion.get(p["reloj"], 0.0))
            if de <= 0:
                continue
            s = float(severidad.get(nombre, 1.0)) ** float(p["acelerador"])
            de_eq = de * s
            c = float(p["regularidad"])
            forma = c * de_eq / float(p["vida_media"])
            rng = self._rng(nombre, comp.instancia)
            incremento = rng.gamma(forma, 1.0 / c) if forma > 0 else 0.0
            ch = p.get("choques")
            if ch:  # choques aleatorios superpuestos (proceso de Poisson compuesto)
                n = rng.poisson(float(ch["tasa_por_unidad"]) * de_eq)
                if n:
                    incremento += float(rng.uniform(*ch["magnitud"], size=n).sum())
            comp.danio += incremento
            comp.exposicion += de
            if not comp.fallado and comp.danio >= 1.0:
                comp.fallado = True
                comp.exposicion_fallo = comp.exposicion

    def sustituir(self, nombre: str):
        """Una sustitución crea una instancia nueva (guía §6.3)."""
        anterior = self.componentes[nombre]
        self._instalar(nombre, anterior.instancia + 1)

    def reparar(self, nombre: str, factor: float):
        """Reparación imperfecta: reduce el daño en la fracción declarada (guía §8.1)."""
        comp = self.componentes[nombre]
        comp.danio *= (1.0 - factor)
        if comp.danio < 1.0:
            comp.fallado = False

    def danio(self, nombre: str) -> float:
        return min(self.componentes[nombre].danio, 1.5)

    def efecto(self, nombre: str, clave: str) -> float:
        return float(self.config["efectos"][nombre][clave])

    def instantanea(self) -> dict:
        return {n: {"danio": c.danio, "instancia": c.instancia, "fallado": c.fallado,
                    "exposicion": c.exposicion} for n, c in self.componentes.items()}
