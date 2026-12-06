"""Pruebas del Monte Carlo de políticas (OE4)."""
import numpy as np

from src.politicas import montecarlo as M


def _correr(n=20):
    cfg, deg, uso = M.cargar()
    cfg["simulacion"]["calentamiento_anios"] = 1
    cfg["simulacion"]["horizontes_anios"] = [2]
    return cfg, M.correr(cfg, deg, uso, n_rep=n, mecanismos=["T05_contactores", "P03_rodillos"])


def test_pareado_misma_trayectoria():
    cfg, t = _correr()
    g = M.por_replica(t, cfg)
    assert set(g.politica) == set(M.POLITICAS)
    assert (g.groupby("politica").replica.nunique() == 20).all()


def test_correctiva_sin_programadas_y_predictiva_menos_fallas():
    cfg, t = _correr(60)
    g = M.por_replica(t, cfg)
    corr = g[g.politica == "correctiva"]
    pred = g[g.politica == "predictiva"]
    assert corr.programadas.sum() == 0
    assert pred.fallas.mean() < corr.fallas.mean()


def test_disponibilidad_en_rango():
    cfg, t = _correr()
    g = M.por_replica(t, cfg)
    assert ((g.disponibilidad > 0.5) & (g.disponibilidad <= 1.0)).all()
    assert np.isfinite(g.costo_total).all()
