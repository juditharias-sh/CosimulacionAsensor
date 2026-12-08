"""Política preventiva por tablas (D-26): conversión de unidades, mecanismos sin intervalo y fechas de sustitución."""
import numpy as np
import pytest

from src.politicas import montecarlo as M


def _cfg(intervalo):
    cfg, _, _ = M.cargar()
    cfg["error_danio_mae"]["X"] = 0.0
    for k in ("repuesto", "horas_reparacion"):
        cfg["costos"][k]["X"] = cfg["costos"][k]["T05_contactores"]
    cfg["costos"]["plazo_repuesto_dias"] = 10
    cfg["politicas"]["preventiva_tablas"]["intervalos"]["X"] = intervalo
    return cfg


# ------------------------------------------------------------------ conversión de unidades
def test_conversion_de_unidades_con_el_uso_del_caso():
    cfg, deg, uso = M.cargar()
    tasas = M.tasas_diarias(uso)
    iv = cfg["politicas"]["preventiva_tablas"]["intervalos"]
    mec = deg["mecanismos"]

    def dias(n):
        return M.intervalo_tabla_dias(iv[n], mec[n]["reloj"], tasas[mec[n]["reloj"]])

    assert dias("T02_aceite") == pytest.approx(18 * 365.25 / 12)          # 547,9 días
    assert dias("P02_correa") == pytest.approx(12 * 365.25)
    assert dias("P03_rodillos") == pytest.approx(5 * 365.25)
    assert dias("T05_contactores") == pytest.approx(3e6 / 800)            # 800 maniobras/día -> 3750 días
    assert dias("P04_contacto_enclavamiento") == pytest.approx(1e6 / 400)  # 400 ciclos/día -> 2500 días
    assert dias("T03_rodamientos") == pytest.approx(12500 / 0.8)          # 0,8 h de motor/día
    assert dias("T04_devanado") == pytest.approx(20000 / 0.8)


def test_unidad_que_no_corresponde_al_reloj_es_error():
    with pytest.raises(ValueError):
        M.intervalo_tabla_dias({"valor": 1000, "unidad": "horas_motor"}, "ciclos_puerta", 400.0)
    with pytest.raises(ValueError):
        M.intervalo_tabla_dias({"valor": 0, "unidad": "meses"}, "horas_motor", 0.8)


# ------------------------------------------------------------------ mecanismos sin intervalo
def test_mecanismos_sin_intervalo_declarados():
    cfg, _, _ = M.cargar()
    iv = cfg["politicas"]["preventiva_tablas"]["intervalos"]
    assert M.intervalo_tabla_dias(iv["T01_engranajes"], "horas_motor", 0.8) is None
    assert M.intervalo_tabla_dias(iv["P01_motor_puerta"], "ciclos_puerta", 400.0) is None
    assert M.intervalo_tabla_dias(None, "horas_motor", 0.8) is None


def test_sin_intervalo_se_comporta_como_correctiva():
    P = {"vida_media": 100.0, "regularidad": 10.0, "reloj": "ciclos_puerta"}
    cfg = _cfg({"valor": None, "unidad": None})
    rng = np.random.default_rng(1)
    inc = rng.gamma(0.5, 0.04, size=(5, 400))
    a, _ = M.simular_mecanismo("X", P, 1.0, inc, np.zeros_like(inc), cfg, "preventiva_tablas", 0, {400})
    b, _ = M.simular_mecanismo("X", P, 1.0, inc, np.zeros_like(inc), cfg, "correctiva", 0, {400})
    for k in ("fallas", "programadas", "repuestos", "mano_obra", "parada_dias"):
        assert np.allclose(a[400][k], b[400][k]), k
    assert a[400]["programadas"].sum() == 0


# ------------------------------------------------------------------ fechas de sustitución
def test_fechas_de_pedido_y_sustitucion():
    # intervalo de 50 días con plazo de 10: pide al cumplir 40 días de servicio, el repuesto llega a los 50 y
    # sustituye ese día; el ciclo se repite. Sin desgaste no hay fallas. El día de índice 49 es el día 50 de servicio.
    P = {"vida_media": 1e9, "regularidad": 10.0, "reloj": "ciclos_puerta"}
    cfg = _cfg({"valor": 50, "unidad": "dias"})
    inc = np.zeros((1, 120))
    res, abajo = M.simular_mecanismo("X", P, 1.0, inc, np.zeros_like(inc), cfg, "preventiva_tablas", 0, {45, 55, 120})
    assert res[45]["programadas"][0] == 0 and res[45]["repuestos"][0] > 0      # pedido hecho, aún sin cambio
    assert res[55]["programadas"][0] == 1
    assert res[120]["programadas"][0] == 2 and res[120]["fallas"][0] == 0
    horas = cfg["costos"]["horas_reparacion"]["X"]
    dias_parada = np.flatnonzero(abajo[0] > 0)
    assert dias_parada[0] == 49                                                 # día 50 de servicio
    assert abajo.sum() == pytest.approx(2 * horas / 24.0)


def test_politica_en_la_campana_y_hallazgo_de_intervalos():
    # D-26: en correa, contactores, rodamientos y devanado el intervalo de tabla supera la vida media del modelo;
    # en aceite, rodillos y enclavamiento es menor. Las vidas del modelo no se cambian.
    cfg, deg, uso = M.cargar()
    assert "preventiva_tablas" in M.POLITICAS and "preventiva_sintetica" in M.POLITICAS
    tasas = M.tasas_diarias(uso)
    iv = cfg["politicas"]["preventiva_tablas"]["intervalos"]
    mayor = set()
    for n, p in deg["mecanismos"].items():
        d = M.intervalo_tabla_dias(iv[n], p["reloj"], tasas[p["reloj"]])
        if d is not None and d > float(p["vida_media"]) / tasas[p["reloj"]]:
            mayor.add(n)
    assert mayor == {"P02_correa", "T05_contactores", "T03_rodamientos", "T04_devanado"}
