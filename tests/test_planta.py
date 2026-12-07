"""Pruebas del modelo de planta (guía técnica §3.5).

Verifican signos, unidades, equilibrio, límites y convergencia ANTES de usar el
modelo para aprendizaje automático. Cada prueba está ligada a un riesgo concreto.
"""

import numpy as np
import pytest

from src.planta import parametros, perfil
from src.planta.degradacion import EstadoDegradacion, cargar_config
from src.planta.puertas import ModeloPuertas
from src.planta.traccion import ModeloTraccion
from src.sensores import virtuales

P, _ = parametros.cargar()
TRAC = ModeloTraccion(P)
PUER = ModeloPuertas(P)
Q = P["cabina.carga_nominal"]


# ---------------------------------------------------------------- perfil
@pytest.mark.parametrize("d", [2.7, 13.5, -5.4, 0.5])
def test_perfil_llega_en_reposo_y_respeta_limites(d):
    prf = perfil.construir(d, 1.0, 0.8, 1.0)
    t = np.linspace(0, prf.duracion, 20001)
    x, v, a = prf.evaluar(t)
    assert x[-1] == pytest.approx(d, abs=1e-9)
    assert v[0] == pytest.approx(0, abs=1e-12) and v[-1] == pytest.approx(0, abs=1e-9)
    assert np.max(np.abs(v)) <= 1.0 + 1e-9
    assert np.max(np.abs(a)) <= 0.8 + 1e-9
    assert np.max(np.abs(np.diff(x))) < 1e-3  # continuidad de posición


# ---------------------------------------------------------------- signos
def _p_crucero(origen, destino, carga):
    s = TRAC.simular_viaje(origen, destino, carga).serie
    crucero = s[(np.abs(s["a"]) < 1e-9) & (np.abs(s["v"]) > 0.5)]
    return float(crucero["p_polea"].mean())


def test_signos_cabina_vacia_subiendo_genera():
    # contrapeso (m_c + 0.5Q) más pesado que la cabina vacía: la carga arrastra al motor
    assert _p_crucero(0, 5, 0.0) < 0


def test_signos_cabina_llena_subiendo_motoriza():
    assert _p_crucero(0, 5, Q) > 0


def test_signos_cabina_llena_bajando_genera():
    assert _p_crucero(5, 0, Q) < 0


def test_signos_cabina_vacia_bajando_motoriza():
    assert _p_crucero(5, 0, 0.0) > 0


def test_media_carga_equilibrada():
    # con carga = k*Q la gravedad se compensa: solo quedan fricción e inercia
    s = TRAC.simular_viaje(0, 5, P["cabina.factor_compensacion"] * Q).serie
    crucero = s[(np.abs(s["a"]) < 1e-9) & (np.abs(s["v"]) > 0.5)]
    f_esperada = P["cabina.friccion_guias"]
    assert crucero["f_polea"].mean() == pytest.approx(f_esperada, rel=1e-6)


# ---------------------------------------------------------------- energía
@pytest.mark.parametrize("o,d,c", [(0, 5, 0.0), (0, 5, 450.0), (5, 0, 450.0), (2, 3, 200.0)])
def test_balance_energia_mecanica_en_polea(o, d, c):
    r = TRAC.simular_viaje(o, d, c, dt=0.002).resumen
    esperado = r["E_potencial_kWh"] + r["E_friccion_guias_kWh"]  # energía cinética neta = 0
    assert r["E_mec_polea_kWh"] == pytest.approx(esperado, rel=1e-3, abs=1e-6)


def test_energia_red_cubre_perdidas_al_motorizar():
    r = TRAC.simular_viaje(0, 5, Q).resumen
    assert r["E_red_motor_kWh"] > r["E_mec_polea_kWh"] > 0


def test_sin_regeneracion_la_red_no_recibe_energia():
    s = TRAC.simular_viaje(5, 0, Q).serie
    assert (s["p_red"] >= P["traccion.potencia_auxiliar"] - 1e-9).all()
    assert s["p_resistencia_frenado"].max() > 0


def test_magnitudes_plausibles():
    r = TRAC.simular_viaje(0, 5, Q).resumen
    assert 1300 < r["rpm_motor_max"] < 2100  # motor de 4 polos a 60 Hz con variador
    assert r["potencia_red_max_W"] < 2.0 * P["traccion.potencia_motor"]


# ---------------------------------------------------------------- convergencia
def test_convergencia_paso_temporal():
    energias = [TRAC.simular_viaje(0, 5, Q, dt=dt).resumen["E_red_kWh"] for dt in (0.04, 0.02, 0.01, 0.005)]
    cambio = abs(energias[-1] - energias[-2]) / energias[-1]
    assert cambio < 1e-3, energias


# ---------------------------------------------------------------- puertas
def test_puerta_duracion_nominal_y_carrera():
    for abrir, t_nom in ((True, P["puertas.tiempo_apertura"]), (False, P["puertas.tiempo_cierre"])):
        r = PUER.simular_movimiento(abrir)
        assert r.resumen["duracion_s"] == pytest.approx(t_nom, rel=0.25)
        x = r.serie["x"].to_numpy()
        carrera = P["puertas.ancho_paso"] / 2
        assert (x[-1] == pytest.approx(carrera)) if abrir else (x[-1] == pytest.approx(0.0, abs=1e-9))


def test_puerta_friccion_aumenta_corriente():
    cfg = cargar_config()
    nueva = EstadoDegradacion(cfg, semilla=1)
    vieja = EstadoDegradacion(cfg, semilla=1)
    vieja.componentes["P03_rodillos"].danio = 0.9
    i0 = PUER.simular_movimiento(True, degr=nueva).resumen["corriente_rms_A"]
    i1 = PUER.simular_movimiento(True, degr=vieja).resumen["corriente_rms_A"]
    assert i1 > 1.5 * i0


def test_puerta_obstaculo_detiene_hoja():
    r = PUER.simular_movimiento(False, obstaculo_en_s=1.0)
    s = r.serie
    assert r.resumen["obstaculo"]
    assert s.loc[s["t"] >= 1.0, "v"].abs().max() == 0.0


# ---------------------------------------------------------------- degradación
def test_degradacion_reproducible_con_semilla():
    cfg = cargar_config()
    a, b = EstadoDegradacion(cfg, 42), EstadoDegradacion(cfg, 42)
    for _ in range(50):
        a.avanzar({"horas_motor": 10, "maniobras": 300, "ciclos_puerta": 300})
        b.avanzar({"horas_motor": 10, "maniobras": 300, "ciclos_puerta": 300})
    assert a.instantanea() == b.instantanea()


def test_vida_media_coincide_con_parametro():
    cfg = cargar_config()
    l = cfg["mecanismos"]["T01_engranajes"]["vida_media"]
    paso = l / 60.0  # paso pequeño frente a la vida para acotar el sobrepaso de primer cruce
    vidas = []
    for s in range(300):
        e = EstadoDegradacion(cfg, s)
        h = 0.0
        while not e.componentes["T01_engranajes"].fallado:
            e.avanzar({"horas_motor": paso})
            h += paso
        vidas.append(h)
    assert np.mean(vidas) == pytest.approx(l, rel=0.08)


def test_sustitucion_crea_instancia_nueva_y_no_altera_otros_flujos():
    cfg = cargar_config()
    a, b = EstadoDegradacion(cfg, 7), EstadoDegradacion(cfg, 7)
    a.sustituir("P03_rodillos")
    for _ in range(20):
        a.avanzar({"ciclos_puerta": 1000})
        b.avanzar({"ciclos_puerta": 1000})
    assert a.componentes["P03_rodillos"].instancia == 1
    assert a.componentes["P02_correa"].danio == b.componentes["P02_correa"].danio


# ---------------------------------------------------------------- sensores
def test_sensores_no_exponen_verdad_del_simulador():
    cfg = cargar_config()
    e = EstadoDegradacion(cfg, 3)
    r = TRAC.simular_viaje(0, 5, Q, degr=e)
    m = virtuales.medir_viaje(r.serie, P, e, np.random.default_rng(0))
    assert not any("danio" in c or "verdad" in c for c in m.columns)


def test_vibracion_crece_con_danio_de_rodamiento():
    cfg = cargar_config()
    rng = np.random.default_rng(0)
    sano, danado = EstadoDegradacion(cfg, 3), EstadoDegradacion(cfg, 3)
    danado.componentes["T03_rodamientos"].danio = 0.8
    r = TRAC.simular_viaje(0, 5, Q)
    v0 = virtuales.medir_viaje(r.serie, P, sano, rng)["vibracion_rms"].max()
    v1 = virtuales.medir_viaje(r.serie, P, danado, rng)["vibracion_rms"].max()
    assert v1 > 2 * v0


def test_detecta_dato_congelado():
    y = np.sin(np.linspace(0, 10, 200))
    q = np.array(["ok"] * 200, dtype=object)
    y2, _ = virtuales.inyectar_fallo_canal(y, q, virtuales.CALIDAD_CONGELADO, 100, 150)
    marca = virtuales.detectar_congelado(y2, ventana=10)
    assert marca[115:150].all() and not marca[:100].any()
