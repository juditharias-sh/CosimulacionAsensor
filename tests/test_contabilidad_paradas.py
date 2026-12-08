"""Contabilidad temporal de paradas en el Monte Carlo (rev. 2026-12-07, D06).

La parada se cuenta día a día dentro de la ventana observada: lo que empieza en el calentamiento entra al
horizonte (carry-in) y lo que pasa del corte queda como parada comprometida, fuera del total.
"""
import numpy as np
import pytest

from src.politicas import montecarlo as M

P = {"vida_media": 100.0, "regularidad": 10.0}
TASA = 1.0  # una unidad de exposición por día -> vida media de 100 días


def _cfg():
    cfg, _, _ = M.cargar()
    cfg["error_danio_mae"]["X"] = 0.0
    for k in ("repuesto", "horas_reparacion"):
        cfg["costos"][k]["X"] = cfg["costos"][k]["T05_contactores"]
    return cfg


def _sim(inc, politica="correctiva", cal=0, cortes=(10,)):
    inc = np.asarray(inc, dtype=float)[None, :]
    res, abajo = M.simular_mecanismo("X", P, TASA, inc, np.zeros_like(inc), _cfg(), politica, cal, set(cortes))
    return res, abajo


def test_sin_fallas():
    res, abajo = _sim(np.full(10, 0.01))
    r = res[10]
    assert r["parada_dias"][0] == 0 and r["fallas"][0] == 0 and r["parada_comprometida_dias"][0] == 0
    assert abajo.sum() == 0


def test_falla_el_ultimo_dia_de_ventana_corta():
    inc = np.zeros(10); inc[9] = 1.5                      # falla en el día 9, último de la ventana de 10 días
    res, _ = _sim(inc)
    r = res[10]
    total = 15 + 1.0 + 2 / 24.0                           # compra urgente + diagnóstico + reparación (contactores)
    assert r["fallas"][0] == 1
    assert r["parada_dias"][0] == pytest.approx(1.0)       # solo el día observado
    assert r["parada_comprometida_dias"][0] == pytest.approx(total - 1.0)


def test_parada_iniciada_en_calentamiento_entra_al_horizonte():
    inc = np.zeros(15); inc[3] = 1.5                      # falla en el día 3 del calentamiento de 5 días
    res, _ = _sim(inc, cal=5, cortes=(10,))
    r = res[10]
    total = 15 + 1.0 + 2 / 24.0                            # termina el día 3 + 16,08
    assert r["fallas"][0] == 0                             # la falla ocurrió antes del horizonte
    assert r["parada_dias"][0] == pytest.approx(10.0)      # todo el horizonte observado está fuera de servicio
    assert r["parada_comprometida_dias"][0] == pytest.approx(3 + total - 15)


def test_parada_que_cruza_el_corte_de_5_a_10():
    inc = np.zeros(10); inc[3] = 1.5
    res, abajo = _sim(inc, cortes=(5, 10))
    total = 15 + 1.0 + 2 / 24.0
    assert res[5]["parada_dias"][0] == pytest.approx(2.0)   # días 3 y 4
    assert res[10]["parada_dias"][0] == pytest.approx(7.0)  # días 3 a 9
    assert res[10]["parada_comprometida_dias"][0] == pytest.approx(3 + total - 10)
    assert abajo.sum() == pytest.approx(7.0)


def test_intervencion_y_pedido_cerca_del_corte():
    # preventiva sintética: con vida de 100 días sustituye a los 70; el pedido sale a los 70 - 90 < 0, es decir,
    # desde el primer día del horizonte, y su costo se registra ese día (convención: costo en el evento)
    cfg = _cfg()
    inc = np.full(71, 0.001)
    res, _ = M.simular_mecanismo("X", P, TASA, inc[None, :], np.zeros((1, 71)), cfg, "preventiva_sintetica", 0, {71})
    r = res[71]
    assert r["repuestos"][0] == pytest.approx(cfg["costos"]["repuesto"]["X"])   # un pedido
    # el repuesto llega el día 90: en la ventana de 71 días no hay stock y no hay sustitución
    assert r["programadas"][0] == 0 and r["parada_dias"][0] == 0


def test_union_no_supera_la_suma():
    cfg, deg, uso = M.cargar()
    cfg["simulacion"]["calentamiento_anios"] = 1
    cfg["simulacion"]["horizontes_anios"] = [2]
    t = M.correr(cfg, deg, uso, n_rep=30, mecanismos=["T05_contactores", "P03_rodillos", "P02_correa"])
    g = M.por_replica(t, cfg)
    assert (g.parada_dias_union <= g.parada_dias + 1e-4).all()
    assert (g.disponibilidad_union >= g.disponibilidad - 1e-9).all()
