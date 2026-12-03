"""Carga de parámetros del caso (config/parametros_caso.yaml).

Devuelve un diccionario plano `{seccion.clave: valor}` en unidades SI y conserva
el origen de cada valor para poder listarlo en el manifiesto de cada corrida.
"""

from __future__ import annotations

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
RUTA_DEFECTO = RAIZ / "config" / "parametros_caso.yaml"

# Conversiones a SI de las unidades que aparecen en el archivo
_FACTOR = {"kW": 1000.0}


def cargar(ruta: str | Path = RUTA_DEFECTO) -> tuple[dict, dict]:
    """Retorna (valores_SI, origenes)."""
    datos = yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))
    valores, origenes = {}, {}
    for seccion, contenido in datos.items():
        if not isinstance(contenido, dict):
            continue
        for clave, item in contenido.items():
            if not isinstance(item, dict) or "valor" not in item:
                continue
            v = item["valor"]
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                v = float(v) * _FACTOR.get(item.get("unidad", ""), 1.0)
            valores[f"{seccion}.{clave}"] = v
            origenes[f"{seccion}.{clave}"] = item.get("origen", "pendiente")
    valores["cabina.masa_contrapeso"] = (
        valores["cabina.masa_cabina"]
        + valores["cabina.factor_compensacion"] * valores["cabina.carga_nominal"]
    )
    origenes["cabina.masa_contrapeso"] = "calculado"
    return valores, origenes


def resumen_origenes(origenes: dict) -> dict:
    conteo: dict[str, int] = {}
    for o in origenes.values():
        conteo[o] = conteo.get(o, 0) + 1
    return conteo
