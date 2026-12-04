"""Pruebas del control de la planta 3D en tiempo real (sin MuJoCo: planta de masa equivalente)."""
import numpy as np
import pytest

from src.planta import parametros
from src.visualizacion.control_tiempo_real import ESTADOS, Accionamiento, OperadorPuertas, PLCEmulado, sensores

P, _ = parametros.cargar()
H = P["edificio.altura_piso"]


def _correr(carga=0.0, kt=0.06, fric=15.0, obst=None, llamadas=((0.5, 3), (25, 0), (45, 5)), t_fin=70.0):
    acc, op, plc = Accionamiento(P, carga), OperadorPuertas(P), PLCEmulado(P)
    z = v = 0.0
    x, vx, dt = op.carrera, 0.0, 0.002
    fmax = kt * 3 * P["puertas.reduccion_operador"] / P["puertas.radio_polea_operador"] * 0.8
    estados, o, err_nivel = [], None, []
    for n in range(int(t_fin / dt)):
        t = n * dt
        for tc, k in llamadas:
            if abs(t - tc) < dt / 2:
                plc.solicitud[k] = True
        hay_obst = obst is not None and obst[0] <= t < obst[1]
        if n % 25 == 0:
            o = plc.ciclo(0.05, sensores(z, v, x, P, hay_obst, False))
            e = ESTADOS[o["GVL_Ordenes.iEstado"]]
            if not estados or estados[-1] != e:
                estados.append(e)
                if e == "LLEGADA":
                    err_nivel.append(abs(z - o["GVL_Ordenes.iPisoDestino"] * H))
        hab = o["GVL_Ordenes.xOrdenSubir"] or o["GVL_Ordenes.xOrdenBajar"]
        f, freno = acc.paso(dt, z, v, o["GVL_Ordenes.iPisoDestino"] * H, hab)
        if freno:
            v = 0.0
        else:
            v += (f - acc.desbalance - P["cabina.friccion_guias"] * np.sign(v)) / acc.m_eq * dt
            z += v * dt
        fd = float(np.clip(op.paso(dt, x, vx, o["GVL_Ordenes.xOrdenAbrir"], o["GVL_Ordenes.xOrdenCerrar"], hay_obst),
                           -fmax, fmax))
        if abs(vx) < 1e-6 and abs(fd) <= fric:
            vx = 0.0
        else:
            vx += (fd - fric * np.sign(vx)) / P["puertas.masa_hojas"] * dt
        x = min(max(x + vx * dt, 0.0), op.carrera)
    return estados, err_nivel, plc


@pytest.mark.parametrize("carga", [0.0, 450.0])
def test_tres_viajes_nivelados(carga):
    estados, err, plc = _correr(carga)
    assert estados.count("LLEGADA") == 3 and "FALLO" not in estados
    assert max(err) < 0.005          # tolerancia del PLC: 10 mm
    assert plc.viajes == 3


def test_obstaculo_reabre_puerta():
    estados, _, _ = _correr(200.0, obst=(19.0, 21.0))
    i = estados.index("CIERRE", 5)
    assert estados[i + 1] == "APERTURA" and "FALLO" not in estados


def test_puerta_sin_fuerza_lleva_a_fallo():
    estados, _, _ = _correr(0.0, kt=0.025, fric=40.0, t_fin=10.0)
    assert "FALLO" in estados
