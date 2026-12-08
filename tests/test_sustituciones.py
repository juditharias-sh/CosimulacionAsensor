"""Registro de sustituciones de la HMI administrativa (B33, revisión 2026-12-07, D01 y D07)."""
import datetime as dt
import json
import re
from pathlib import Path

from src.hmi_admin import indicadores as I
from src.hmi_admin import modelo as M

RAIZ = Path(__file__).resolve().parents[1]


def _vida(sust=None, viajes=0.0):
    mec, uso = M.cargar_mecanismos(), M.cargar_uso()
    return {f["mecanismo"]: f for f in M.vida_consumida(mec, uso, 3.0, viajes, viajes, 2 * viajes, sust)}


def test_sustitucion_individual_conserva_los_demas(tmp_path):
    antes = _vida()
    ruta = tmp_path / "reg.json"
    ev = I.registrar_sustitucion("T05_contactores", antes["T05_contactores"]["exposicion_total"], "admin", ruta,
                                 dt.datetime(2026, 12, 7, 8, 0))
    despues = _vida(I.ultima_sustitucion(I.cargar_sustituciones(ruta)))
    assert despues["T05_contactores"]["fraccion"] == 0.0 and despues["T05_contactores"]["sustituido"]
    for k, f in antes.items():
        if k != "T05_contactores":
            assert despues[k]["fraccion"] == f["fraccion"] and not despues[k]["sustituido"]
    assert ev["tipo"] == "sustitucion" and ev["supuesto_restauracion"] == "sustitucion_perfecta"


def test_campos_y_persistencia_tras_reinicio(tmp_path):
    ruta = tmp_path / "reg.json"
    I.registrar_sustitucion("P02_correa", 1234.5, "tecnico1", ruta, dt.datetime(2026, 12, 7, 9, 30))
    # "reinicio": se vuelve a leer el archivo desde cero, como al abrir de nuevo la HMI
    reg = json.loads(ruta.read_text(encoding="utf-8"))
    assert reg[0]["fecha"] == "2026-12-07T09:30:00" and reg[0]["mecanismo"] == "P02_correa"
    assert reg[0]["exposicion_total"] == 1234.5 and reg[0]["usuario"] == "tecnico1"
    assert "no autenticado" in reg[0]["usuario_fuente"]
    assert I.ultima_sustitucion(I.cargar_sustituciones(ruta)) == {"P02_correa": 1234.5}


def test_vida_despues_de_la_sustitucion_cuenta_desde_ella(tmp_path):
    ruta = tmp_path / "reg.json"
    base = _vida()["T05_contactores"]["exposicion_total"]
    I.registrar_sustitucion("T05_contactores", base, "", ruta)
    f = _vida(I.ultima_sustitucion(I.cargar_sustituciones(ruta)), viajes=1000)["T05_contactores"]
    assert abs(f["exposicion"] - 2000.0) < 1e-6        # 1000 viajes x 2 maniobras desde el cambio


def test_registro_no_escribe_en_el_plc():
    # inspección estática: la HMI administrativa no contiene llamadas de escritura OPC UA
    src = (RAIZ / "src" / "hmi_admin" / "hmi_admin.py").read_text(encoding="utf-8")
    src += (RAIZ / "src" / "hmi_admin" / "indicadores.py").read_text(encoding="utf-8")
    assert not re.search(r"write_value|write_values|set_value|write_attribute", src)


def test_salir_de_mantenimiento_no_reinicia_mecanismos():
    src = (RAIZ / "src" / "hmi_admin" / "hmi_admin.py").read_text(encoding="utf-8")
    assert src.count("I.registrar_sustitucion(") == 1   # solo el botón del selector registra cambios


# ---------------------------------------------------------------- calidad del dato (D07)
def test_faltan_ambas_variables_de_alarma():
    assert I.estado_alarmas(None, None) == "sin_dato"
    assert I.estado_alarmas(0, None) == "sin_dato"
    assert I.estado_alarmas(0, 0) == "sin_alarmas"
    assert I.estado_alarmas(4, 0) == "alarmas"


def test_muestra_vieja_con_transporte_vivo():
    assert I.calidad_muestra({}, 10.0) == "ausente"
    assert I.calidad_muestra({"x": 1, "_t": 9.5}, 10.0) == "valido"
    assert I.calidad_muestra({"x": 1, "_t": 5.0}, 10.0) == "caducado"


def test_hueco_sin_observacion_no_se_imputa():
    d = I.Disponibilidad()
    d.actualizar(1, 50.0)          # reposo observado
    d.sin_observacion(30.0)        # enlace caído
    d.actualizar(8, 20.0)          # vuelve en falla: solo cuenta lo observado
    assert abs(d.valor - 50 / 70) < 1e-12
    assert abs(d.cobertura - 70 / 100) < 1e-12


def test_reinicio_del_contador_no_reduce_viajes():
    c = I.ContadorSesion()
    for v in (100, 105, 110):
        c.actualizar(v)
    assert c.total == 10
    c.actualizar(0)                # el PLC se reinicia
    c.actualizar(3)
    assert c.total == 13 and c.reinicios == 1
    c.actualizar(None)
    assert c.total == 13


def test_edad_comun_en_los_lanzadores():
    for f in ("src/visualizacion/planta3d_con_codesys.bat", "src/visualizacion/prueba_B28_tres_apps.bat"):
        t = (RAIZ / f).read_text(encoding="utf-8")
        assert "set EDAD=" in t and t.count("--edad %EDAD%") == 2
