"""Revisión 2026-12-07 (D04): categorías excluyentes del aviso de pedido del bosque B24.

Reutiliza los datos de la corrida publicada (results/B24_nucleo_predictivo_20261203_183122/datos), vuelve a
ajustar SOLO el bosque con la misma semilla, partición y calibración de ejecutar_B24.py, y clasifica cada vida
de prueba en una sola categoría:
  sin_aviso   : el P10 nunca cruzó plazo + 30 días (no se asigna anticipación)
  tardio      : anticipación < 90 días
  en_ventana  : 90 <= anticipación <= 270 días (270 = 3 x 90 en este experimento, no es norma industrial)
  temprano    : anticipación > 270 días
Comprueba además que las tasas agregadas coinciden con metricas_rul.csv (a_tiempo = en_ventana + temprano,
prematuro = temprano). No cambia semillas, límites ni subconjuntos.
Uso: py -m src.pronostico.categorias_aviso_B24
"""
from __future__ import annotations

import json
import platform
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn

from src.planta import parametros
from src.pronostico import flota, modelos

RAIZ = Path(__file__).resolve().parents[2]
FUENTE = RAIZ / "results" / "B24_nucleo_predictivo_20261203_183122"


def main():
    man = json.loads((FUENTE / "manifiesto.json").read_text(encoding="utf-8"))
    arg = man["argumentos"]
    p, _ = parametros.cargar()
    vpd, plazo = p["uso.viajes_dia"], p["logistica.plazo_repuesto"]
    tabla = pd.read_csv(FUENTE / "datos" / "flota.csv.gz")
    eventos = pd.read_csv(FUENTE / "datos" / "eventos.csv")
    t = modelos.suavizar(tabla)
    ent_u = set(range(arg["entrenamiento"]))
    u_cal = set(range(int(arg["entrenamiento"] * 0.8), arg["entrenamiento"]))
    pub = pd.read_csv(FUENTE / "metricas_rul.csv")
    filas, vidas = [], []
    for mec in modelos.INDICADOR:
        d = flota.etiquetar_rul(t, eventos, mec)
        cens = d.groupby("trayectoria")["censurada"].first()
        d = d[~d["censurada"]]
        ent, pru = d[d["unidad"].isin(ent_u)], d[~d["unidad"].isin(ent_u)]
        ajuste = ent[~ent["unidad"].isin(u_cal)]
        cal = ent[ent["unidad"].isin(u_cal)]
        m = modelos.RULBosque(mec, semilla=arg["semilla"]).ajustar(ajuste).calibrar(cal)
        _, lo, _ = m.predecir(pru, intervalo=True)
        lim = (plazo + 30) * vpd
        x = pru.assign(lo=lo).sort_values(["trayectoria", "edad_viajes"])
        cat = {"sin_aviso": 0, "tardio": 0, "en_ventana": 0, "temprano": 0}
        for tr, g in x.groupby("trayectoria"):
            av = g[g["lo"] <= lim]
            if av.empty:
                c, a = "sin_aviso", None
            else:
                a = av["rul_viajes"].iloc[0] / vpd
                c = "tardio" if a < plazo else ("en_ventana" if a <= 3 * plazo else "temprano")
            cat[c] += 1
            vidas.append({"mecanismo": mec, "trayectoria": tr, "categoria": c, "anticipacion_dias": a})
        n = sum(cat.values())
        r = pub[(pub.mecanismo == mec) & (pub.modelo == "bosque")].iloc[0]
        filas.append({"mecanismo": mec, "vidas_prueba": n, **cat,
                      "unidades_ajuste": len(ajuste.unidad.unique()), "unidades_calibracion": len(cal.unidad.unique()),
                      "unidades_prueba": len(pru.unidad.unique()),
                      "vidas_censuradas_excluidas": int(cens.sum()),
                      "a_tiempo_publicado": r["aviso_a_tiempo"], "a_tiempo_reconstruido": (cat["en_ventana"] + cat["temprano"]) / n,
                      "prematuro_publicado": r["aviso_prematuro_>3plazo"], "prematuro_reconstruido": cat["temprano"] / n,
                      "sin_aviso_publicado": r["sin_aviso"], "sin_aviso_reconstruido": cat["sin_aviso"] / n})
    out = RAIZ / "results" / f"B24_revision_avisos_{datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True)
    res = pd.DataFrame(filas)
    res.to_csv(out / "categorias_aviso.csv", index=False, float_format="%.4f")
    pd.DataFrame(vidas).to_csv(out / "anticipacion_por_vida.csv", index=False, float_format="%.1f")
    (out / "manifiesto.json").write_text(json.dumps({
        "fuente": FUENTE.name, "argumentos_fuente": arg, "plazo_dias": plazo, "ventana_dias": [plazo, 3 * plazo],
        "python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
        "scikit-learn": sklearn.__version__, "scikit-learn_fuente": man.get("versiones", {}).get("scikit-learn")},
        indent=2, ensure_ascii=False), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(res.to_string(index=False))
    print(out)


if __name__ == "__main__":
    main()
