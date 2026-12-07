import numpy as np

from src.pronostico import flota, modelos


def test_simulacion_determinista_y_sin_dependencia_de_procesos():
    a, ea = flota.simular_flota(2, 5, 4e5, procesos=1)
    b, eb = flota.simular_flota(2, 5, 4e5, procesos=2)
    assert a.equals(b) and ea.equals(eb)


def test_modelos_no_usan_columnas_de_verdad():
    for mec in modelos.INDICADOR:
        for cols in (modelos.RULBosque(mec).cols, modelos.RULEstadoDanio(mec).cols):
            assert not any(c.startswith("verdad") or c.startswith("rul") for c in cols)


def test_suavizado_es_causal():
    t, _ = flota.simular_flota(1, 3, 4e5)
    s1 = modelos.suavizar(t)
    t2 = t.copy()
    t2.loc[t2.index[-1], modelos.OBSERVABLES] *= 100  # alterar el futuro
    s2 = modelos.suavizar(t2)
    cols = [f"s_{c}" for c in modelos.OBSERVABLES]
    assert np.allclose(s1[cols].iloc[:-1], s2[cols].iloc[:-1])
