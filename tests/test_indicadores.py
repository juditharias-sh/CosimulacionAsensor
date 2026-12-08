"""Pruebas de los indicadores de gestión de la HMI administrativa (OE3, B32)."""
import datetime as dt

from src.hmi_admin import indicadores as I
from src.hmi_admin import modelo as M


def test_energia_usa_B22_y_auxiliares():
    cfg = I.cargar_energia()
    assert cfg["kwh_viaje"] is not None and 0.001 < cfg["kwh_viaje"] < 0.05
    e = I.energia(cfg, viajes_sesion=100, horas_sesion=1.0)
    assert abs(e["sesion_kwh"] - (100 * cfg["kwh_viaje"] + cfg["kw_aux"])) < 1e-12
    assert abs(e["dia_kwh"] - (400 * cfg["kwh_viaje"] + 24 * cfg["kw_aux"])) < 1e-9


def test_disponibilidad_por_tiempo_en_estado():
    d = I.Disponibilidad()
    assert d.valor is None
    d.actualizar(1, 90.0)   # REPOSO
    d.actualizar(8, 10.0)   # FALLO
    assert abs(d.valor - 0.9) < 1e-12
    d.actualizar(6, 100.0, cadena_ok=False)  # cadena abierta cuenta como fuera de servicio
    assert abs(d.valor - 0.45) < 1e-12


def test_referencia_b29_tiene_todas_las_politicas():
    ref = I.cargar_referencia_b29()
    pols = {r["politica"] for r in ref if r["horizonte"] == 10}
    assert {"correctiva", "preventiva_tablas", "preventiva_sintetica", "condicion", "predictiva"} <= pols
    assert all(0.9 < r["disponibilidad"] <= 1 for r in ref)


def test_pronostico_intervalo_ordenado_y_regla_de_pedido():
    mec, uso, pol = M.cargar_mecanismos(), M.cargar_uso(), I.cargar_politica()
    hoy = dt.date(2026, 12, 7)
    pron = I.pronostico(M.vida_consumida(mec, uso, 3.0, 0, 0, 0), mec, uso, pol, hoy)
    assert len(pron) == len(mec)
    for r in pron:
        assert 0 <= r["p10_d"] <= r["p50_d"] <= r["p90_d"]
        if r["nivel"] >= 2:
            assert r["p10_d"] <= pol["plazo"] + pol["margen"]
            assert r["fecha_pedido"] == hoy
        else:
            assert r["fecha_pedido"] > hoy
    # contactores (≈3,4 años de vida) a los 3 años ya deben pedirse
    c = {r["mecanismo"]: r for r in pron}["T05_contactores"]
    assert c["nivel"] >= 2
    # nueva instalación: nada que pedir
    nuevo = I.pronostico(M.vida_consumida(mec, uso, 0.0, 0, 0, 0), mec, uso, pol, hoy)
    assert all(r["nivel"] == 0 for r in nuevo if r["mecanismo"] not in ("T05_contactores",))
    assert I.proximas_intervenciones(pron, 3)[0]["fecha_intervencion"] <= I.proximas_intervenciones(pron, 3)[-1]["fecha_intervencion"]


def test_vida_vencida_pide_sustituir():
    mec, uso, pol = M.cargar_mecanismos(), M.cargar_uso(), I.cargar_politica()
    pron = I.pronostico(M.vida_consumida(mec, uso, 30.0, 0, 0, 0), mec, uso, pol)
    assert all(r["nivel"] == 3 and r["p90_d"] == 0 for r in pron if r["danio"] >= 1)


def test_energia_no_cuenta_dos_veces_los_auxiliares():
    cfg = I.cargar_energia()
    # energía del motor sola: menor que la media de red con auxiliares (5,5 Wh)
    assert 0.004 < cfg["kwh_viaje"] < 0.0055


def test_sustitucion_reinicia_la_vida_del_mecanismo(tmp_path):
    mec, uso = M.cargar_mecanismos(), M.cargar_uso()
    antes = {f["mecanismo"]: f for f in M.vida_consumida(mec, uso, 3.0, 0, 0, 0)}
    ruta = tmp_path / "reg.json"
    I.registrar_sustitucion("T05_contactores", antes["T05_contactores"]["exposicion_total"], "prueba", ruta)
    sust = I.ultima_sustitucion(I.cargar_sustituciones(ruta))
    despues = {f["mecanismo"]: f for f in M.vida_consumida(mec, uso, 3.0, 0, 0, 1000, sust)}
    assert despues["T05_contactores"]["fraccion"] == 1000 / 1e6
    assert despues["T02_aceite"]["fraccion"] == antes["T02_aceite"]["fraccion"]
    assert despues["T05_contactores"]["sustituido"]
