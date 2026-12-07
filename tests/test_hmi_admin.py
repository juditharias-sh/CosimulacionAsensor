"""Pruebas de la lógica de la HMI administrativa (sin interfaz gráfica)."""
from src.hmi_admin import modelo as M


def test_decodificar_alarmas():
    assert M.decodificar_alarmas(0) == []
    assert M.decodificar_alarmas(0x0008) == ["Contactor sin confirmación"]
    assert M.decodificar_alarmas(0x0090) == ["Cadena de seguridad abierta en marcha", "Sobrerrecorrido de la cabina"]
    assert M.decodificar_alarmas(None) == []


def test_nombre_estado():
    assert M.nombre_estado(8) == "FALLO"
    assert M.nombre_estado(None) == "—"


def test_vida_consumida_por_edad():
    mec, uso = M.cargar_mecanismos(), M.cargar_uso()
    filas = {f["mecanismo"]: f for f in M.vida_consumida(mec, uso, 0.0, 0, 0, 0)}
    assert all(f["fraccion"] == 0 for f in filas.values())
    filas = {f["mecanismo"]: f for f in M.vida_consumida(mec, uso, 1.0, 0, 0, 0)}
    # aceite: 0,8 h/día * 365 / 1500 h ≈ 0,195 por año (D-13: ≈ 5 años)
    assert abs(filas["T02_aceite"]["fraccion"] - 0.8 * 365 / 1500) < 1e-9
    # contactores: 400 viajes * 2 maniobras * 365 / 1e6 ≈ 0,292 por año (≈ 3,4 años)
    assert abs(filas["T05_contactores"]["fraccion"] - 400 * 2 * 365 / 1e6) < 1e-9
    assert filas["T05_contactores"]["anios_restantes"] > 2


def test_vida_suma_conteo_del_plc():
    mec, uso = M.cargar_mecanismos(), M.cargar_uso()
    f = {x["mecanismo"]: x for x in M.vida_consumida(mec, uso, 0.0, 100, 50, 200)}
    assert f["T05_contactores"]["exposicion"] == 200
    assert f["P03_rodillos"]["exposicion"] == 50


def test_fuente_demo_completa():
    fuente = M.FuenteDemo()
    claves = {f"{g}.{v}" for g, vs in M.VARIABLES.items() for v in vs}
    for _ in range(200):
        d = fuente.leer(0.25)
    assert claves <= set(d)
    assert 0 <= d["GVL_Planta.rPosCabina"] <= 5 * 2.7 + 1e-9
