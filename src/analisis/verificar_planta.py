"""Bloque 2.2 - Corrida de verificación del modelo de planta (guía §3.5).

Genera, en results/<run_id>/:
  manifiesto.json                 parámetros, origen de cada valor, versión Git, semillas
  casos_traccion.csv              vacía/llena x subida/bajada + viaje de un piso
  convergencia_paso.csv           energía por viaje vs paso de integración
  casos_puertas.csv               apertura/cierre nominal, con fricción añadida y obstáculo
  fig_viaje_lleno_subida.png      perfil, par y potencia de un viaje
  fig_puerta_friccion.png         corriente del operador sana vs rodillos degradados

Etiqueta de evidencia de todas las salidas: salida de modelo de planta aislado
(antes de la integración con CODESYS/FluidSIM).

Uso: python -m src.analisis.verificar_planta
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.planta import parametros  # noqa: E402
from src.planta.degradacion import EstadoDegradacion, cargar_config  # noqa: E402
from src.planta.puertas import ModeloPuertas  # noqa: E402
from src.planta.traccion import ModeloTraccion  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]


def _git():
    try:
        rev = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, text=True).strip()
        sucio = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=RAIZ, text=True).strip())
        return rev, sucio
    except Exception:
        return "?", None


def main():
    run_id = dt.datetime.now().strftime("B22_verificacion_planta_%Y%m%d_%H%M%S")
    out = RAIZ / "results" / run_id
    out.mkdir(parents=True, exist_ok=True)
    p, origen = parametros.cargar()
    trac, puer = ModeloTraccion(p), ModeloPuertas(p)
    q = p["cabina.carga_nominal"]

    # --- casos de tracción
    casos = [("vacia_subida", 0, 5, 0.0), ("llena_subida", 0, 5, q), ("vacia_bajada", 5, 0, 0.0),
             ("llena_bajada", 5, 0, q), ("media_subida", 0, 5, 0.5 * q), ("un_piso_llena", 2, 3, q)]
    filas = []
    for nombre, o, d, c in casos:
        r = trac.simular_viaje(o, d, c, dt=0.005).resumen
        r["caso"] = nombre
        r["error_balance_mec"] = r["E_mec_polea_kWh"] - (r["E_potencial_kWh"] + r["E_friccion_guias_kWh"])
        filas.append(r)
    pd.DataFrame(filas).to_csv(out / "casos_traccion.csv", index=False)

    # --- convergencia
    conv = [{"dt_s": h, "E_red_kWh": trac.simular_viaje(0, 5, q, dt=h).resumen["E_red_kWh"]}
            for h in (0.08, 0.04, 0.02, 0.01, 0.005, 0.0025)]
    dfc = pd.DataFrame(conv)
    dfc["cambio_rel_vs_mas_fino"] = (dfc["E_red_kWh"] - dfc["E_red_kWh"].iloc[-1]) / dfc["E_red_kWh"].iloc[-1]
    dfc.to_csv(out / "convergencia_paso.csv", index=False)

    # --- puertas
    cfg = cargar_config()
    sano = EstadoDegradacion(cfg, semilla=1)
    degr = EstadoDegradacion(cfg, semilla=1)
    degr.componentes["P03_rodillos"].danio = 0.8
    filas_p = []
    for nombre, abrir, est, obs in (("apertura_sana", True, sano, None), ("cierre_sano", False, sano, None),
                                     ("apertura_rodillos_D0.8", True, degr, None),
                                     ("cierre_obstaculo_1s", False, sano, 1.0)):
        r = puer.simular_movimiento(abrir, degr=est, obstaculo_en_s=obs).resumen
        r["caso"] = nombre
        filas_p.append(r)
    pd.DataFrame(filas_p).to_csv(out / "casos_puertas.csv", index=False)

    # --- figuras
    s = trac.simular_viaje(0, 5, q, dt=0.005).serie
    fig, ax = plt.subplots(3, 1, figsize=(8, 7), sharex=True)
    ax[0].plot(s["t"], s["v"], label="v (m/s)")
    ax[0].plot(s["t"], s["a"], label="a (m/s²)")
    ax[0].legend(); ax[0].set_ylabel("cinemática")
    ax[1].plot(s["t"], s["t_motor"]); ax[1].set_ylabel("par motor (N·m)")
    ax[2].plot(s["t"], s["p_red"] / 1000, label="red")
    ax[2].plot(s["t"], s["p_polea"] / 1000, label="polea")
    ax[2].legend(); ax[2].set_ylabel("potencia (kW)"); ax[2].set_xlabel("t (s)")
    fig.suptitle("Viaje 0→5, cabina llena (modelo aislado, parámetros de escenario)")
    fig.tight_layout(); fig.savefig(out / "fig_viaje_lleno_subida.png", dpi=130); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 3.5))
    for est, et in ((sano, "rodillos sanos"), (degr, "rodillos D=0.8")):
        sp = puer.simular_movimiento(True, degr=est).serie
        ax.plot(sp["t"], sp["corriente"], label=et)
    ax.set_xlabel("t (s)"); ax.set_ylabel("corriente operador (A)"); ax.legend()
    ax.set_title("Apertura de puertas: efecto de la fricción de rodillos (modelo aislado)")
    fig.tight_layout(); fig.savefig(out / "fig_puerta_friccion.png", dpi=130); plt.close(fig)

    rev, sucio = _git()
    manifiesto = {
        "run_id": run_id, "objetivo": "Bloque 2.2 - verificación del modelo de planta aislado",
        "etiqueta_evidencia": "salida de modelo de planta aislado (sin integración)",
        "git": rev, "cambios_locales": sucio, "semillas": {"degradacion": 1},
        "parametros": p, "origen_parametros": parametros.resumen_origenes(origen),
        "advertencia": "Todos los parámetros con origen 'supuesto' son de escenario; reemplazar con fuentes.",
    }
    (out / "manifiesto.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
