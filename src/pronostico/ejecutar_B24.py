"""Bloque 2.4 — núcleo predictivo (OE2): simulación de vidas, monitor de condición y RUL.

Uso:  python -m src.pronostico.ejecutar_B24 [--entrenamiento 30] [--prueba 10] [--anios 30] [--procesos 2]

Escribe results/B24_<marca>/ con:
  datos/flota.csv.gz, datos/eventos.csv     (salida de cosimulación reducida; etiqueta de evidencia)
  metricas_rul.csv, metricas_alarmas.csv    (resultado de campaña)
  figuras/*.png, manifiesto.json, LEEME.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn

from src.planta import parametros
from src.pronostico import flota, modelos

RAIZ = Path(__file__).resolve().parents[2]
# Paleta categórica validada (orden fijo): azul, naranja, aguamarina; texto en grises
C_SERIE = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]  # azul, naranja, aguamarina, violeta
C_TEXTO, C_TEXTO2, C_REJILLA = "#191919", "#666666", "#e6e6e6"
NOMBRE_MODELO = {"vida_tipica": "Vida típica (sin señales)", "tendencia": "Extrapolación de tendencia",
                 "bosque": "Bosque aleatorio (RUL directo)", "estado": "Daño estimado + proceso gamma"}


def _estilo(ax, titulo, xl, yl):
    ax.set_title(titulo, loc="left", fontsize=11, color=C_TEXTO)
    ax.set_xlabel(xl, color=C_TEXTO2, fontsize=9)
    ax.set_ylabel(yl, color=C_TEXTO2, fontsize=9)
    ax.grid(True, color=C_REJILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=C_TEXTO2, labelsize=8)


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:16]


def evaluar_alarmas(t, alar, eventos, vpd):
    filas = []
    for mec in modelos.INDICADOR:
        d = t[["unidad", "paso", "viajes", f"verdad_instancia_{mec}", f"verdad_danio_{mec}"]].copy()
        d["al"] = alar[mec].to_numpy()
        d["inicio"] = d["al"] & ~d.groupby("unidad")["al"].shift(1, fill_value=False)
        falsas = int((d["inicio"] & (d[f"verdad_danio_{mec}"] < 0.5)).sum())
        anios_unidad = len(d["unidad"].unique()) * (d["viajes"].max() / vpd / 365)
        ev = eventos[eventos["mecanismo"] == mec]
        detect, antic = 0, []
        for _, e in ev.iterrows():
            seg = d[(d["unidad"] == e["unidad"]) & (d[f"verdad_instancia_{mec}"] == e["instancia"]) & d["al"]]
            if len(seg):
                detect += 1
                antic.append((e["viajes_fin"] - seg["viajes"].min()) / vpd)
        filas.append({"mecanismo": mec, "indicador": modelos.INDICADOR[mec], "fallos": len(ev),
                      "fallos_con_alarma_previa": detect,
                      "tasa_deteccion": detect / len(ev) if len(ev) else np.nan,
                      "anticipacion_mediana_dias": float(np.median(antic)) if antic else np.nan,
                      "anticipacion_p10_dias": float(np.quantile(antic, 0.1)) if antic else np.nan,
                      "alarmas_con_danio_bajo_por_unidad_anio": falsas / anios_unidad})
    return pd.DataFrame(filas)


def aviso_pedido(d, lo, vpd, plazo_dias):
    """Aviso de pedido de repuesto: primera vez que el límite inferior (p10) del RUL cae por debajo del
    plazo de reposición + 30 días de margen. Se evalúa si llega a tiempo y si es prematuro."""
    lim = (plazo_dias + 30) * vpd
    x = d.assign(lo=lo).sort_values(["trayectoria", "edad_viajes"])
    a_tiempo, prematuro, sin_aviso, antic = 0, 0, 0, []
    for _, g in x.groupby("trayectoria"):
        av = g[g["lo"] <= lim]
        if av.empty:
            sin_aviso += 1
            continue
        rul_real = av["rul_viajes"].iloc[0] / vpd
        antic.append(rul_real)
        a_tiempo += rul_real >= plazo_dias
        prematuro += rul_real > 3 * plazo_dias
    n = x["trayectoria"].nunique()
    return {"aviso_a_tiempo": a_tiempo / n, "aviso_prematuro_>3plazo": prematuro / n,
            "sin_aviso": sin_aviso / n,
            "anticipacion_aviso_mediana_dias": float(np.median(antic)) if antic else float("nan")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrenamiento", type=int, default=30)
    ap.add_argument("--prueba", type=int, default=10)
    ap.add_argument("--anios", type=float, default=30)
    ap.add_argument("--procesos", type=int, default=2)
    ap.add_argument("--semilla", type=int, default=20261203)
    ap.add_argument("--min_vidas", type=int, default=10)
    ap.add_argument("--reusar", help="carpeta datos/ de una corrida previa con los mismos argumentos")
    a = ap.parse_args()

    p, _ = parametros.cargar()
    vpd = p["uso.viajes_dia"]
    vpp = 4000.0
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = RAIZ / "results" / f"B24_nucleo_predictivo_{marca}"
    (out / "datos").mkdir(parents=True)
    (out / "figuras").mkdir()
    t0 = time.time()

    n = a.entrenamiento + a.prueba
    if a.reusar:  # misma simulación determinista; evita repetirla al ajustar solo los modelos
        tabla = pd.read_csv(Path(a.reusar) / "flota.csv.gz")
        eventos = pd.read_csv(Path(a.reusar) / "eventos.csv")
    else:
        tabla, eventos = flota.simular_flota(n, a.semilla, a.anios * 365 * vpd, procesos=a.procesos,
                                             viajes_por_paso=vpp)
    tabla.to_csv(out / "datos" / "flota.csv.gz", index=False, float_format="%.6g")
    eventos.to_csv(out / "datos" / "eventos.csv", index=False)
    t_sim = time.time() - t0

    t = modelos.suavizar(tabla)
    ent_u = set(range(a.entrenamiento))
    es_ent = t["unidad"].isin(ent_u)
    ref = modelos.ReferenciaSano().ajustar(t[es_ent])

    # ---- anomalía global y alarmas por mecanismo (evaluadas en unidades de prueba)
    t["d2_anomalia"] = ref.anomalia(t)
    alar = modelos.alarmas_por_mecanismo(t, ref)
    tp, alp = t[~es_ent], alar[~es_ent]
    ev_p = eventos[eventos["unidad"] >= a.entrenamiento]
    m_al = evaluar_alarmas(tp, alp, ev_p, vpd)
    m_al.to_csv(out / "metricas_alarmas.csv", index=False)

    # ---- RUL por mecanismo
    filas_m, preds_guardadas, importancias = [], {}, {}
    for mec, ind in modelos.INDICADOR.items():
        d = flota.etiquetar_rul(t, eventos, mec)
        d = d[~d["censurada"]]
        ent, pru = d[d["unidad"].isin(ent_u)], d[~d["unidad"].isin(ent_u)]
        n_ent, n_pru = ent["trayectoria"].nunique(), pru["trayectoria"].nunique()
        if n_ent < a.min_vidas or n_pru < 3:
            filas_m.append({"mecanismo": mec, "modelo": "—", "vidas_entrenamiento": n_ent,
                            "vidas_prueba": n_pru, "nota": f"insuficientes vidas completas (< {a.min_vidas})"})
            continue
        mods = {"vida_tipica": modelos.RULVidaTipica().ajustar(ent),
                "tendencia": modelos.RULTendencia(ind, vpp).ajustar(ent),
                "bosque": None,
                "estado": modelos.RULEstadoDanio(mec, semilla=a.semilla).ajustar(ent)}
        # bosque: ajuste en el 80 % de las unidades de entrenamiento, calibración conformal en el 20 %
        u_cal = set(range(int(a.entrenamiento * 0.8), a.entrenamiento))
        mods["bosque"] = (modelos.RULBosque(mec, semilla=a.semilla)
                          .ajustar(ent[~ent["unidad"].isin(u_cal)])
                          .calibrar(ent[ent["unidad"].isin(u_cal)]))
        guard = {"trayectoria": pru["trayectoria"].to_numpy(), "edad": pru["edad_viajes"].to_numpy(),
                 "real": pru["rul_viajes"].to_numpy()}
        for nombre, m in mods.items():
            if nombre == "bosque":
                pr, lo, hi = m.predecir(pru, intervalo=True)
                mm = modelos.metricas(pru, pr, vpd, lo, hi)
                guard.update(lo=lo, hi=hi)
                mm.update(aviso_pedido(pru, lo, vpd, p["logistica.plazo_repuesto"]))
                importancias[mec] = m.importancias().head(6).round(3).to_dict()
            else:
                pr = m.predecir(pru)
                mm = modelos.metricas(pru, pr, vpd)
            if nombre == "estado":
                dh = m.danio(pru)
                dv = np.clip(pru[f"verdad_danio_{mec}"].to_numpy(), 0, 1)
                mm.update({"danio_MAE": float(np.mean(np.abs(dh - dv))),
                           "danio_r2": float(1 - np.sum((dh - dv) ** 2) / np.sum((dv - dv.mean()) ** 2))})
            guard[nombre] = pr
            filas_m.append({"mecanismo": mec, "modelo": nombre, "vidas_entrenamiento": n_ent,
                            "vidas_prueba": n_pru, **mm})
        preds_guardadas[mec] = guard
    m_rul = pd.DataFrame(filas_m)
    m_rul.to_csv(out / "metricas_rul.csv", index=False, float_format="%.4g")

    # ---- figuras
    figuras(t, tabla, eventos, m_rul, preds_guardadas, vpd, a.entrenamiento, out / "figuras", ref)

    manif = {"bloque": "2.4", "etiqueta_evidencia": "salida de cosimulación reducida + resultado de campaña",
             "fecha": marca, "argumentos": vars(a), "viajes_por_paso": vpp, "viajes_dia": vpd,
             "unidades_entrenamiento": sorted(ent_u),
             "unidades_prueba": list(range(a.entrenamiento, n)),
             "semillas_unidad": f"{a.semilla} + id_unidad",
             "sha256_config": {f: _sha(RAIZ / "config" / f) for f in
                               ("degradacion.yaml", "parametros_caso.yaml")},
             "versiones": {"python": platform.python_version(), "numpy": np.__version__,
                           "pandas": pd.__version__, "scikit-learn": sklearn.__version__},
             "segundos_simulacion": round(t_sim, 1), "segundos_total": round(time.time() - t0, 1),
             "fallos_por_mecanismo": eventos.groupby("mecanismo").size().to_dict(),
             "importancias_bosque_top6": importancias}
    (out / "manifiesto.json").write_text(json.dumps(manif, indent=2, ensure_ascii=False), encoding="utf-8")
    print(out)
    print(m_al.round(3).to_string())
    print(m_rul.round(1).to_string())


def figuras(t, tabla, eventos, m_rul, preds, vpd, n_ent, carpeta, ref):
    plt.rcParams.update({"font.family": "DejaVu Sans"})
    # 1) MAE por mecanismo y modelo (barras agrupadas)
    r = m_rul[m_rul["modelo"].isin(NOMBRE_MODELO)]
    mecs = list(dict.fromkeys(r["mecanismo"]))
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    w = 0.2
    for i, (k, nom) in enumerate(NOMBRE_MODELO.items()):
        v = [r[(r.mecanismo == m) & (r.modelo == k)]["MAE_dias"].iloc[0] for m in mecs]
        ax.bar(np.arange(len(mecs)) + (i - 1.5) * w, v, w * 0.92, color=C_SERIE[i], label=nom)
    ax.set_xticks(np.arange(len(mecs)), [m.split("_", 1)[0] for m in mecs])
    _estilo(ax, "Error absoluto medio del RUL en unidades de prueba", "Mecanismo", "MAE (días)")
    ax.legend(frameon=False, fontsize=8)
    fig.text(0.01, 0.005, "Datos simulados (supuestos de escenario). Partición por unidades.",
             fontsize=7, color=C_TEXTO2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(carpeta / "B24_mae_rul_por_mecanismo.png")
    plt.close(fig)

    # 2) RUL predicho vs real en una trayectoria de prueba por mecanismo (los dos con más vidas)
    for mec in [m for m in ("T05_contactores", "T02_aceite", "P03_rodillos") if m in preds]:
        g = preds[mec]
        tray = pd.Series(g["trayectoria"]).value_counts().index[0]
        s = g["trayectoria"] == tray
        x = g["edad"][s] / vpd
        fig, ax = plt.subplots(figsize=(7, 4), dpi=150)
        ax.fill_between(x, g["lo"][s] / vpd, g["hi"][s] / vpd, color=C_SERIE[2], alpha=0.18,
                        linewidth=0, label="Intervalo 10–90 % (bosque)")
        ax.plot(x, g["real"][s] / vpd, color=C_TEXTO, lw=2, ls="--", label="RUL verdadero")
        for i, k in enumerate(NOMBRE_MODELO):
            ax.plot(x, g[k][s] / vpd, color=C_SERIE[i], lw=2, label=NOMBRE_MODELO[k])
        _estilo(ax, f"{mec}: RUL en una vida de prueba ({tray})", "Edad de la instancia (días)",
                "RUL (días)")
        ax.set_ylim(bottom=0)
        ax.legend(frameon=False, fontsize=8)
        fig.text(0.01, 0.005, "Datos simulados.", fontsize=7, color=C_TEXTO2)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(carpeta / f"B24_rul_trayectoria_{mec}.png")
        plt.close(fig)

    # 3) Indicador observable suavizado vs daño verdadero (contactores) — validación del indicador
    u = n_ent
    d = t[t["unidad"] == u]
    fig, axs = plt.subplots(2, 1, figsize=(7, 5), dpi=150, sharex=True)
    anios = d["viajes"] / vpd / 365
    axs[0].plot(anios, d["retardo_km_ms"], color="#9dc8f7", lw=1, label="Medido por paso")
    axs[0].plot(anios, d["s_retardo_km_ms"], color=C_SERIE[0], lw=2, label="Mediana móvil causal")
    _estilo(axs[0], f"Unidad de prueba {u}: retardo de cierre de contactor", "", "Retardo (ms)")
    axs[0].legend(frameon=False, fontsize=8)
    axs[1].plot(anios, d["verdad_danio_T05_contactores"], color=C_TEXTO, lw=2)
    _estilo(axs[1], "Daño verdadero (solo evaluación; no entra al monitor)", "Años de servicio",
            "Daño D")
    fig.text(0.01, 0.005, "Datos simulados. Cada caída a cero es una sustitución.", fontsize=7,
             color=C_TEXTO2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(carpeta / "B24_indicador_vs_danio_contactores.png")
    plt.close(fig)

    # 4) Índice de anomalía global (Mahalanobis) en la misma unidad
    fig, ax = plt.subplots(figsize=(7, 3.5), dpi=150)
    ax.plot(anios, d["d2_anomalia"], color=C_SERIE[0], lw=1.5, label="Distancia² de Mahalanobis")
    ax.axhline(ref.umbral_d2, color=C_TEXTO2, lw=1, ls="--", label="Umbral (percentil 99.5 de referencia)")
    ax.set_yscale("log")
    _estilo(ax, f"Unidad de prueba {u}: índice de anomalía global", "Años de servicio", "D² (escala log)")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(carpeta / "B24_anomalia_global.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
