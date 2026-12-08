"""OE4 · Monte Carlo pareado de políticas de mantenimiento (guía §8, D-02, D-22).

Compara, sobre las MISMAS trayectorias de desgaste (números aleatorios comunes):
  * correctiva      — se repara al fallar.
  * preventiva_tablas    — sustitución a intervalos de fabricantes y normas (D-26), pedido anticipado; los
                           mecanismos sin intervalo quedan en correctivo.
  * preventiva_sintetica — sustitución al 70 % de la vida media del propio generador (D05), pedido anticipado.
  * condicion       — umbrales sobre el daño estimado con señales externas (error de B24).
  * predictiva      — RUL p10 desde el daño estimado + inventario (D-14, D-15).
  * sin_informacion — contraste (guía §9.8): la regla predictiva con un predictor sin información útil
                      (daño = edad / vida media).

Modelo: cada mecanismo acumula daño D con el proceso gamma de config/degradacion.yaml sobre su reloj de
exposición (paso diario, tasas de uso de parametros_caso.yaml); D >= 1 es falla. Antes del horizonte hay un
calentamiento (edad de la instalación) con mantenimiento correctivo, común a todas las políticas. Costos y
tiempos: config/politicas.yaml (supuestos de escenario). La indisponibilidad del ascensor es la suma de las
paradas de cada mecanismo; desde la rev. 2026-12-07 se reporta además la unión diaria de paradas
(disponibilidad_union) y la parada se contabiliza día a día dentro de la ventana observada (D06): una parada
iniciada en el calentamiento cuenta desde el inicio del horizonte y la que cruza el corte se trunca; lo que queda
después del corte se guarda aparte como parada_comprometida_dias. Repuestos y mano de obra se registran el día del
evento (pedido, falla o sustitución).

Uso:
  py -m src.politicas.montecarlo                     # corrida principal (400 réplicas, 5 y 10 años)
  py -m src.politicas.montecarlo --sensibilidad      # + barrido de plazo de repuesto y costo de parada
Salida: results/B29_montecarlo_<marca>/{resumen.csv, por_replica.csv.gz, por_mecanismo.csv, pareado.csv,
        sensibilidad.csv, figuras/*.png, manifiesto.json, LEEME.md}
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

RAIZ = Path(__file__).resolve().parents[2]
POLITICAS = ["correctiva", "preventiva_tablas", "preventiva_sintetica", "condicion", "predictiva", "sin_informacion",
             "predictiva_sin_stock", "edad_sin_stock"]
# Rev. 2026-12-07 (D05): la preventiva aplica 0,70 x vida media del propio generador, no tablas de un fabricante;
# el contraste por edad recibe el mismo stock mínimo que la predictiva (comparación principal con inventario igual)
# y el factor inventario se mide aparte con predictiva_sin_stock y edad_sin_stock (contraste anterior).
# Rev. 2026-12-08 (D-26): se agrega preventiva_tablas con intervalos de fabricantes y normas, independientes del
# generador; la regla del 70 % se conserva como preventiva_sintetica.
NOMBRES = {"correctiva": "Correctiva", "preventiva_tablas": "Preventiva por tablas",
           "preventiva_sintetica": "Preventiva sintética 70 %", "condicion": "Basada en condición",
           "predictiva": "Predictiva + inventario", "sin_informacion": "Edad + mismo inventario",
           "predictiva_sin_stock": "Predictiva sin stock mínimo", "edad_sin_stock": "Edad sin stock mínimo"}
CON_STOCK = {"predictiva", "sin_informacion"}
MIDEN = {"condicion", "predictiva", "predictiva_sin_stock"}
REGLA_RUL = {"predictiva", "sin_informacion", "predictiva_sin_stock", "edad_sin_stock"}
POR_EDAD = {"sin_informacion", "edad_sin_stock"}
HORAS_MOTOR_DIA = 0.8  # D-13
DIAS_ANIO = 365.25
UNIDADES_CALENDARIO = {"anios": DIAS_ANIO, "meses": DIAS_ANIO / 12.0, "dias": 1.0}


def cargar(ruta_pol=None, ruta_deg=None, ruta_caso=None):
    pol = yaml.safe_load(Path(ruta_pol or RAIZ / "config" / "politicas.yaml").read_text(encoding="utf-8"))
    deg = yaml.safe_load(Path(ruta_deg or RAIZ / "config" / "degradacion.yaml").read_text(encoding="utf-8"))
    caso = yaml.safe_load(Path(ruta_caso or RAIZ / "config" / "parametros_caso.yaml").read_text(encoding="utf-8"))
    uso = {k: float(v["valor"]) for k, v in caso["uso"].items()}
    return pol, deg, uso


def tasas_diarias(uso):
    vpd = uso["viajes_dia"]
    return {"horas_motor": HORAS_MOTOR_DIA, "maniobras": vpd * uso["maniobras_por_viaje"],
            "ciclos_puerta": vpd * uso["ciclos_puerta_por_viaje"]}


def intervalo_tabla_dias(intervalo, reloj, tasa):
    """Intervalo de tabla convertido a días de servicio del mecanismo (D-26).

    Unidades de calendario (anios, meses, dias) se convierten con 365,25 días por año. Unidades de exposición deben
    coincidir con el reloj del mecanismo y se dividen por su tasa diaria (parametros_caso.yaml, D-13).
    Devuelve None si el mecanismo no tiene cambio programado (valor nulo).
    """
    if not intervalo or intervalo.get("valor") is None:
        return None
    v, u = float(intervalo["valor"]), intervalo.get("unidad")
    if v <= 0:
        raise ValueError(f"intervalo no positivo: {intervalo}")
    if u in UNIDADES_CALENDARIO:
        return v * UNIDADES_CALENDARIO[u]
    if u == reloj:
        return v / float(tasa)
    raise ValueError(f"unidad '{u}' no corresponde al reloj '{reloj}' del mecanismo ni a una unidad de calendario")


def trayectorias(nombre, p, tasa, n_rep, n_dias, semilla):
    """Incrementos diarios de daño (n_rep x n_dias) y ruido de estimación AR(1), comunes a todas las políticas."""
    rng = np.random.default_rng(np.random.SeedSequence([semilla, zlib.crc32(nombre.encode())]))
    c, L = float(p["regularidad"]), float(p["vida_media"])
    inc = rng.gamma(c * tasa / L, 1.0 / c, size=(n_rep, n_dias))
    ch = p.get("choques")
    if ch:
        n = rng.poisson(float(ch["tasa_por_unidad"]) * tasa, size=(n_rep, n_dias))
        inc += n * rng.uniform(*ch["magnitud"], size=(n_rep, n_dias))
    # ruido de estimación del daño: AR(1) diario con correlación 0,98 (señales suavizadas, D-14)
    e = rng.standard_normal((n_rep, n_dias))
    ruido = np.empty_like(e)
    ruido[:, 0] = e[:, 0]
    a = 0.98
    for t in range(1, n_dias):
        ruido[:, t] = a * ruido[:, t - 1] + np.sqrt(1 - a * a) * e[:, t]
    return inc, ruido


def simular_mecanismo(nombre, p, tasa, inc, ruido, cfg, politica, dias_cal, cortes):
    """Simula un mecanismo bajo una política. Devuelve {corte: dict de arreglos por réplica}."""
    co, po = cfg["costos"], cfg["politicas"]
    n_rep, n_dias = inc.shape
    vida_d = float(p["vida_media"]) / tasa                       # vida media en días
    c = float(p["regularidad"])
    sigma = float(cfg["error_danio_mae"][nombre]) * 1.2533
    precio = float(co["repuesto"][nombre])
    horas = float(co["horas_reparacion"][nombre])
    plazo = float(co["plazo_repuesto_dias"])
    rep_prog = horas / 24.0                                      # parada por sustitución programada (días)
    rep_corr = float(co["diagnostico_dias"]) + horas / 24.0
    mo, rec = float(co["mano_obra_hora"]), float(co["recargo_correctivo"])
    cp = float(co["costo_parada_dia"])
    ten = float(co["tenencia_anual"]) * precio / 365.0
    stock_min = 1 if (politica in CON_STOCK and vida_d < 6 * 365) else 0

    D = np.zeros(n_rep); edad = np.zeros(n_rep)
    baja_hasta = np.zeros(n_rep); stock = np.zeros(n_rep); llega = np.full(n_rep, np.inf)
    acum = {k: np.zeros(n_rep) for k in ("repuestos", "mano_obra", "parada_costo", "tenencia", "parada_dias",
                                          "fallas", "programadas", "urgentes")}
    salida, inicio = {}, dias_cal
    n_h = n_dias - inicio
    abajo = np.zeros((n_rep, n_h))            # fracción del día fuera de servicio
    for t in range(n_dias):
        activa_pol = t >= inicio
        if t == inicio:                                           # el horizonte empieza aquí
            for v in acum.values():
                v[:] = 0
        op = t >= baja_hasta
        D[op] += inc[op, t]
        edad[op] += 1
        # llegada de pedidos
        lleg = llega <= t
        stock[lleg] += 1
        llega[lleg] = np.inf
        # fallas
        f = op & (D >= 1.0)
        if f.any():
            con = f & (stock > 0)
            pend = f & ~con & np.isfinite(llega)
            urg = f & ~con & ~pend
            parada = np.zeros(n_rep)
            parada[con] = rep_corr
            parada[pend] = np.maximum(llega[pend] - t, 0) + rep_corr
            parada[urg] = float(co["compra_urgente_dias"]) + rep_corr
            stock[con] -= 1
            llega[pend] = np.inf
            acum["repuestos"][urg] += precio * float(co["recargo_compra_urgente"])
            acum["urgentes"][urg] += 1
            acum["mano_obra"][f] += horas * mo * rec
            acum["fallas"][f] += 1
            baja_hasta[f] = t + parada[f]
            D[f] = 0.0; edad[f] = 0.0
        # decisiones de la política (solo dentro del horizonte; en el calentamiento todas son correctivas)
        pol = politica if activa_pol else "correctiva"
        if pol != "correctiva":
            vivas = op & ~f
            if pol in ("preventiva_sintetica", "preventiva_tablas"):
                # sintética: 0,70 x vida media del generador; tablas: intervalo de fabricante o norma (None: sin cambio)
                Lp = (float(po["preventiva_sintetica"]["fraccion_vida"]) * vida_d if pol == "preventiva_sintetica"
                      else intervalo_tabla_dias(po["preventiva_tablas"]["intervalos"].get(nombre), p.get("reloj"), tasa))
                if Lp is None:
                    pedir = sustituir = np.zeros(n_rep, dtype=bool)
                else:
                    pedir = vivas & (edad >= Lp - plazo)
                    sustituir = vivas & (edad >= Lp)
            else:
                if pol in POR_EDAD:
                    Dh, s_est = edad / vida_d, 0.0
                else:
                    Dh, s_est = D + sigma * ruido[:, t], sigma
                if pol == "condicion":
                    pedir = vivas & (Dh >= float(po["condicion"]["umbral_pedido"]))
                    sustituir = vivas & (Dh >= float(po["condicion"]["umbral_sustitucion"]))
                else:
                    resto = np.clip(1.0 - Dh, 0.02, None)
                    cv = np.sqrt(1.0 / (c * resto) + (s_est / resto) ** 2)
                    p10 = np.where(Dh >= 1.0, 0.0, resto * vida_d * np.clip(1.0 - 1.2816 * cv, 0.05, None))
                    pedir = vivas & (p10 <= plazo + float(po["predictiva"]["margen_pedido_dias"]))
                    sustituir = vivas & (p10 <= float(po["predictiva"]["umbral_sustitucion_dias"]))
            nuevo = pedir & (stock + np.isfinite(llega) < 1)
            llega[nuevo] = t + plazo
            acum["repuestos"][nuevo] += precio
            hacer = sustituir & (stock > 0)
            stock[hacer] -= 1
            acum["mano_obra"][hacer] += horas * mo
            acum["programadas"][hacer] += 1
            baja_hasta[hacer] = t + rep_prog
            D[hacer] = 0.0; edad[hacer] = 0.0
            if stock_min:
                rep = (stock + np.isfinite(llega) < stock_min)
                llega[rep] = t + plazo
                acum["repuestos"][rep] += precio
        if activa_pol:
            acum["tenencia"] += stock * ten
            # parada observada en el día t: intersección de [t, t+1) con [inicio de la parada, baja_hasta)
            frac = np.clip(baja_hasta - t, 0.0, 1.0)
            acum["parada_dias"] += frac
            acum["parada_costo"] += frac * cp
            abajo[:, t - inicio] = frac
        dia_h = t - inicio + 1
        if dia_h in cortes:
            salida[dia_h] = {k: v.copy() for k, v in acum.items()}
            salida[dia_h]["parada_comprometida_dias"] = np.maximum(baja_hasta - (t + 1), 0.0)
    return salida, abajo


def correr(cfg, deg, uso, n_rep=None, semilla=None, mecanismos=None):
    sim = cfg["simulacion"]
    n_rep = n_rep or int(sim["replicas"])
    semilla = semilla if semilla is not None else int(sim["semilla"])
    cal = int(round(float(sim["calentamiento_anios"]) * 365))
    horizontes = [int(h) for h in sim["horizontes_anios"]]
    cortes = {int(round(h * 365)): h for h in horizontes}
    n_dias = cal + max(cortes)
    tasas = tasas_diarias(uso)
    filas = []
    union = {pol: np.zeros((n_rep, max(cortes))) for pol in POLITICAS}
    for nombre, p in deg["mecanismos"].items():
        if mecanismos and nombre not in mecanismos:
            continue
        tasa = tasas[p["reloj"]]
        inc, ruido = trayectorias(nombre, p, tasa, n_rep, n_dias, semilla)
        for pol in POLITICAS:
            res, abajo = simular_mecanismo(nombre, p, tasa, inc, ruido, cfg, pol, cal, set(cortes))
            np.maximum(union[pol], abajo, out=union[pol])
            for dia_h, acum in res.items():
                df = pd.DataFrame(acum)
                df["replica"] = np.arange(n_rep)
                df["mecanismo"], df["politica"], df["horizonte_anios"] = nombre, pol, cortes[dia_h]
                filas.append(df)
    t = pd.concat(filas, ignore_index=True)
    t["monitoreo"] = 0.0
    # unión diaria de paradas entre mecanismos (cota inferior de la parada del ascensor; la suma es la superior)
    u = []
    for pol in POLITICAS:
        for dia_h, h in cortes.items():
            u.append(pd.DataFrame({"politica": pol, "horizonte_anios": h, "replica": np.arange(n_rep),
                                   "parada_dias_union": union[pol][:, :dia_h].sum(axis=1)}))
    t.attrs["union"] = pd.concat(u, ignore_index=True)
    return t


def por_replica(t, cfg):
    g = t.groupby(["politica", "horizonte_anios", "replica"], as_index=False).sum(numeric_only=True)
    if "union" in t.attrs:
        g = g.merge(t.attrs["union"], on=["politica", "horizonte_anios", "replica"], how="left")
    mide = g["politica"].isin(MIDEN)
    g.loc[mide, "monitoreo"] = float(cfg["costos"]["monitoreo_anual"]) * g.loc[mide, "horizonte_anios"]
    g["costo_total"] = g[["repuestos", "mano_obra", "parada_costo", "tenencia", "monitoreo"]].sum(axis=1)
    g["disponibilidad"] = 1.0 - g["parada_dias"] / (g["horizonte_anios"] * 365.0)
    if "parada_dias_union" in g:
        g["disponibilidad_union"] = 1.0 - g["parada_dias_union"] / (g["horizonte_anios"] * 365.0)
    return g


def resumir(g):
    def q(x, a):
        return float(np.quantile(x, a))
    filas = []
    for (pol, h), d in g.groupby(["politica", "horizonte_anios"]):
        filas.append({"politica": pol, "horizonte_anios": h, "replicas": len(d),
                      "costo_medio": d.costo_total.mean(), "costo_p10": q(d.costo_total, .1),
                      "costo_p90": q(d.costo_total, .9), "repuestos": d.repuestos.mean(),
                      "mano_obra": d.mano_obra.mean(), "parada_costo": d.parada_costo.mean(),
                      "tenencia": d.tenencia.mean(), "monitoreo": d.monitoreo.mean(),
                      "disponibilidad_media": d.disponibilidad.mean(), "parada_dias_media": d.parada_dias.mean(),
                      "disponibilidad_union_media": d.disponibilidad_union.mean() if "disponibilidad_union" in d else np.nan,
                      "parada_comprometida_media": d.parada_comprometida_dias.mean(),
                      "fallas_media": d.fallas.mean(), "programadas_media": d.programadas.mean(),
                      "compras_urgentes_media": d.urgentes.mean()})
    r = pd.DataFrame(filas)
    r["orden"] = r.politica.map({p: i for i, p in enumerate(POLITICAS)})
    return r.sort_values(["horizonte_anios", "orden"]).drop(columns="orden")


def pareado(g, base="correctiva"):
    filas = []
    for h, dh in g.groupby("horizonte_anios"):
        b = dh[dh.politica == base].set_index("replica")
        for pol in POLITICAS:
            if pol == base:
                continue
            d = dh[dh.politica == pol].set_index("replica").loc[b.index]
            for met, mejor_si in (("costo_total", -1), ("parada_dias", -1), ("fallas", -1)):
                diff = d[met] - b[met]
                se = diff.std(ddof=1) / np.sqrt(len(diff))
                filas.append({"horizonte_anios": h, "politica": pol, "metrica": met, "media_dif": diff.mean(),
                              "ic95_inf": diff.mean() - 1.96 * se, "ic95_sup": diff.mean() + 1.96 * se,
                              "prob_mejor_que_correctiva": float(((diff * mejor_si) > 0).mean()),
                              "cambio_relativo": diff.mean() / b[met].mean() if b[met].mean() else np.nan})
    return pd.DataFrame(filas)


def contrastes(g):
    """Diferencias pareadas que separan información y stock (D05). Diferencia = A - B por réplica."""
    pares = [("predictiva", "sin_informacion", "información (estimador vs edad) con el mismo inventario"),
             ("predictiva", "predictiva_sin_stock", "stock mínimo dentro de la regla predictiva"),
             ("sin_informacion", "edad_sin_stock", "stock mínimo dentro de la regla por edad"),
             ("predictiva_sin_stock", "edad_sin_stock", "información sin stock mínimo"),
             ("predictiva", "preventiva_sintetica", "predictiva frente a preventiva sintética"),
             ("predictiva", "preventiva_tablas", "predictiva frente a preventiva por tablas"),
             ("preventiva_tablas", "preventiva_sintetica", "intervalos de tabla frente a regla sintética del 70 %")]
    filas = []
    for h, dh in g.groupby("horizonte_anios"):
        for A, B, que in pares:
            a = dh[dh.politica == A].set_index("replica")
            b = dh[dh.politica == B].set_index("replica").loc[a.index]
            for met in ("costo_total", "parada_dias", "fallas", "disponibilidad"):
                d = a[met] - b[met]
                se = d.std(ddof=1) / np.sqrt(len(d))
                filas.append({"horizonte_anios": h, "A": A, "B": B, "efecto": que, "metrica": met,
                              "media_dif": d.mean(), "ic95_inf": d.mean() - 1.96 * se, "ic95_sup": d.mean() + 1.96 * se,
                              "semiancho": 1.96 * se})
    return pd.DataFrame(filas)


def sensibilidad(cfg, deg, uso, n_rep):
    filas = []
    casos = ([("plazo_repuesto_dias", v) for v in (30, 90, 180)] + [("costo_parada_dia", v) for v in (40, 120, 300)]
             + [("monitoreo_anual", v) for v in (0, 200, 400)]
             + [("aceite_tablas_meses", v) for v in cfg["politicas"]["preventiva_tablas"].get("sensibilidad_aceite_meses", [])])
    for clave, v in casos:
        c2 = json.loads(json.dumps(cfg))
        if clave == "aceite_tablas_meses":   # D-26: 18 meses base, 36 meses sensibilidad
            c2["politicas"]["preventiva_tablas"]["intervalos"]["T02_aceite"] = {"valor": v, "unidad": "meses"}
        else:
            c2["costos"][clave] = v
        c2["simulacion"]["horizontes_anios"] = [10]
        g = por_replica(correr(c2, deg, uso, n_rep=n_rep), c2)
        r = resumir(g)
        for _, x in r.iterrows():
            filas.append({"parametro": clave, "valor": v, "politica": x.politica, "costo_medio": x.costo_medio,
                          "disponibilidad_media": x.disponibilidad_media, "fallas_media": x.fallas_media})
    return pd.DataFrame(filas)


# ------------------------------------------------------------------ figuras
COLORES = {"correctiva": "#D55E00", "preventiva_tablas": "#CC79A7", "preventiva_sintetica": "#E69F00", "condicion": "#56B4E9", "predictiva": "#0072B2",
           "sin_informacion": "#999999", "predictiva_sin_stock": "#9ecae1", "edad_sin_stock": "#cccccc"}
CORTO = {"correctiva": "Correctiva", "preventiva_tablas": "Preventiva\ntablas", "preventiva_sintetica": "Preventiva\nsintética", "condicion": "Condición",
         "predictiva": "Predictiva", "sin_informacion": "Edad +\ninventario", "predictiva_sin_stock": "Predictiva\nsin stock",
         "edad_sin_stock": "Edad\nsin stock"}  # paleta Okabe-Ito (segura para daltonismo)


def figuras(g, r, sens, carpeta):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    carpeta.mkdir(exist_ok=True)
    rot = "Datos simulados · parámetros de escenario (config/politicas.yaml)"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    for h in sorted(g.horizonte_anios.unique()):
        rr = r[r.horizonte_anios == h].set_index("politica").loc[POLITICAS]
        fig, ax = plt.subplots(figsize=(11.5, 4.8))
        partes = [("repuestos", "Repuestos", "#4C566A"), ("mano_obra", "Mano de obra", "#81A1C1"),
                  ("parada_costo", "Parada", "#BF616A"), ("tenencia", "Inventario", "#A3BE8C"),
                  ("monitoreo", "Monitoreo", "#B48EAD")]
        base = np.zeros(len(rr))
        x = np.arange(len(rr))
        for col, lab, colr in partes:
            ax.bar(x, rr[col], bottom=base, color=colr, label=lab, width=0.6, edgecolor="white", linewidth=1)
            base += rr[col].values
        for i, v in enumerate(base):
            ax.text(i, v * 1.01, f"{v:,.0f}", ha="center", va="bottom", fontsize=9)
        ax.set_xticks(x, [CORTO[p] for p in POLITICAS], fontsize=8)
        ax.set_ylabel("Costo medio por ascensor (u.m.)")
        ax.set_ylim(0, base.max() * 1.10)   # espacio para las etiquetas bajo el título
        ax.set_title(f"Costo de mantenimiento a {h} años por política (media de {int(rr.replicas.iloc[0])} réplicas)")
        ax.legend(ncol=5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2))
        ax.grid(axis="y", color="#e5e7eb")
        fig.text(0.01, 0.01, rot, fontsize=7, color="#6b7280")
        fig.tight_layout()
        fig.savefig(carpeta / f"costo_por_politica_{h}a.png", dpi=150)
        plt.close(fig)

        dh = g[g.horizonte_anios == h]
        n = len(POLITICAS)
        fig, axs = plt.subplots(1, 2, figsize=(12.5, 4.4))
        datos = [dh[dh.politica == p].costo_total.values for p in POLITICAS]
        bp = axs[0].boxplot(datos, patch_artist=True, showfliers=False, widths=0.55)
        for patch, p in zip(bp["boxes"], POLITICAS):
            patch.set_facecolor(COLORES[p]); patch.set_alpha(0.85)
        axs[0].set_xticks(range(1, n + 1), [CORTO[p] for p in POLITICAS], fontsize=8)
        axs[0].set_ylabel("Costo total por réplica (u.m.)")
        axs[0].set_title("Costo: caja P25-P75, bigotes 1,5 RIC", fontsize=10)
        axs[0].grid(axis="y", color="#e5e7eb")
        for i, p in enumerate(POLITICAS):
            v = 100 * dh[dh.politica == p].disponibilidad
            axs[1].errorbar(i, v.mean(), yerr=[[v.mean() - v.quantile(.1)], [v.quantile(.9) - v.mean()]],
                            fmt="o", color=COLORES[p], capsize=3, ms=6)
            axs[1].text(i + 0.12, v.mean(), f"{v.mean():.2f}", fontsize=8, va="center")
        axs[1].set_xticks(range(n), [CORTO[p] for p in POLITICAS], fontsize=8)
        axs[1].set_ylabel("Disponibilidad (%)")
        lo = 100 * dh.disponibilidad.quantile(.05)
        axs[1].set_ylim(np.floor(lo) - 0.5, 100.2)
        axs[1].set_title(f"Disponibilidad: media y P10-P90 (eje desde {np.floor(lo) - 0.5:.1f} %)", fontsize=10)
        axs[1].grid(axis="y", color="#e5e7eb")
        fig.suptitle(f"Horizonte {h} años · {int(dh.replica.nunique())} réplicas pareadas", fontsize=11)
        fig.text(0.01, 0.01, rot, fontsize=7, color="#6b7280")
        fig.tight_layout()
        fig.savefig(carpeta / f"distribucion_disponibilidad_{h}a.png", dpi=150)
        plt.close(fig)

    if sens is not None and len(sens):
        fig, axs = plt.subplots(1, 3, figsize=(13, 4))
        for ax, par, lab in zip(axs, ("plazo_repuesto_dias", "costo_parada_dia", "monitoreo_anual"),
                                ("Plazo de repuesto (días)", "Costo de parada (u.m./día)", "Costo de monitoreo (u.m./año)")):
            s = sens[sens.parametro == par]
            for p in POLITICAS:
                sp = s[s.politica == p].sort_values("valor")
                ax.plot(sp.valor, sp.costo_medio, marker="o", color=COLORES[p], label=NOMBRES[p], linewidth=2)
            ax.set_xlabel(lab); ax.set_ylabel("Costo medio a 10 años (u.m.)")
            ax.grid(color="#e5e7eb")
        axs[0].legend(frameon=False, fontsize=8)
        fig.suptitle("Sensibilidad del costo a 10 años", fontsize=11)
        fig.text(0.01, 0.01, rot, fontsize=7, color="#6b7280")
        fig.tight_layout()
        fig.savefig(carpeta / "sensibilidad_10a.png", dpi=150)
        plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replicas", type=int, default=None)
    ap.add_argument("--sensibilidad", action="store_true")
    ap.add_argument("--replicas-sensibilidad", type=int, default=150)
    ap.add_argument("--salida", default="results")
    a = ap.parse_args()
    t0 = time.time()
    cfg, deg, uso = cargar()
    carpeta = Path(a.salida) / f"B29_montecarlo_{dt.datetime.now():%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True, exist_ok=True)
    t = correr(cfg, deg, uso, n_rep=a.replicas)
    g = por_replica(t, cfg)
    r = resumir(g)
    pr = pareado(g)
    ct = contrastes(g)
    mec = t.groupby(["politica", "horizonte_anios", "mecanismo"], as_index=False)[
        ["fallas", "programadas", "urgentes", "parada_dias", "repuestos", "mano_obra"]].mean()
    sens = sensibilidad(cfg, deg, uso, a.replicas_sensibilidad) if a.sensibilidad else None
    r.to_csv(carpeta / "resumen.csv", index=False, float_format="%.4f")
    pr.to_csv(carpeta / "pareado.csv", index=False, float_format="%.4f")
    ct.to_csv(carpeta / "contrastes.csv", index=False, float_format="%.4f")
    mec.to_csv(carpeta / "por_mecanismo.csv", index=False, float_format="%.4f")
    g.to_csv(carpeta / "por_replica.csv.gz", index=False, float_format="%.3f")
    if sens is not None:
        sens.to_csv(carpeta / "sensibilidad.csv", index=False, float_format="%.4f")
    figuras(g, r, sens, carpeta / "figuras")
    sha = {n: hashlib.sha256((RAIZ / "config" / n).read_bytes()).hexdigest()[:12]
           for n in ("politicas.yaml", "degradacion.yaml", "parametros_caso.yaml")}
    manif = {"run_id": carpeta.name, "etiqueta_evidencia": "resultado de campaña Monte Carlo (datos simulados)",
             "argumentos": vars(a), "replicas": int(g.replica.nunique()), "politicas": POLITICAS,
             "config_sha256_12": sha, "simulacion": cfg["simulacion"], "python": sys.version,
             "numpy": np.__version__, "pandas": pd.__version__, "so": platform.platform(),
             "duracion_s": round(time.time() - t0, 1)}
    (carpeta / "manifiesto.json").write_text(json.dumps(manif, indent=2, ensure_ascii=False), encoding="utf-8")
    print(r.to_string(index=False))
    print(f"\nRegistro: {carpeta.resolve()}  ({manif['duracion_s']} s)")
    return carpeta


if __name__ == "__main__":
    main()
