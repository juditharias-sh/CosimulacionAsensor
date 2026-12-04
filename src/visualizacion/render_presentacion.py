"""B26b — Renders de presentación: fotografías 1080p por cámara y clips cortos por escenario.

Todo sale de la misma física MuJoCo (mundo3d.py) y del mismo control que usa la planta en tiempo real
(control_tiempo_real.py, con el PLC emulado). Nada se dibuja "a mano": la posición de la cabina, las
puertas, las lámparas de contactores y el freno son el estado simulado en ese instante.

Uso:
  py -m src.visualizacion.render_presentacion                    # fotos + todos los clips
  py -m src.visualizacion.render_presentacion --solo fotos
  py -m src.visualizacion.render_presentacion --solo clips --clips viaje,puertas
Opciones: --ancho/--alto (1920×1080), --fps 30, --edad-gastada 9 (años para la puerta degradada),
          --sin-rotulo (imágenes limpias), --salida results/B26_presentacion.
Clips: viaje (planta baja → piso 5), maquinas (sala de máquinas en marcha), puertas (operador nuevo vs.
       degradado lado a lado), multicamara (2×2), obstaculo (cortina de luz y reapertura).
Etiqueta: datos simulados, parámetros de escenario.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from src.planta import parametros
from src.visualizacion.control_tiempo_real import ESTADOS, Accionamiento, OperadorPuertas, PLCEmulado, sensores
from src.visualizacion.mundo3d import CAMARAS, Mundo3D

ROTULO = "Datos simulados · parámetros de escenario · MuJoCo"


# ------------------------------------------------------------------ rótulos
def _fuente(tam):
    from PIL import ImageFont
    try:
        from matplotlib import font_manager
        return ImageFont.truetype(font_manager.findfont("DejaVu Sans"), tam)
    except Exception:
        return ImageFont.load_default()


def rotular(img, titulo, subtitulo="", esquina=None):
    """Banda inferior semitransparente con título; `esquina` = texto pequeño arriba a la izquierda."""
    from PIL import Image, ImageDraw
    im = Image.fromarray(img).convert("RGBA")
    capa = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(capa)
    W, H = im.size
    e = max(H / 1080, 0.4)
    banda = int(110 * e)
    dr.rectangle([0, H - banda, W, H], fill=(20, 24, 30, 170))
    dr.text((int(36 * e), H - banda + int(16 * e)), titulo, font=_fuente(int(38 * e)), fill=(255, 255, 255, 255))
    pie = f"{subtitulo}   ·   {ROTULO}" if subtitulo else ROTULO
    dr.text((int(36 * e), H - banda + int(66 * e)), pie, font=_fuente(int(22 * e)), fill=(215, 220, 228, 255))
    if esquina:
        f = _fuente(int(24 * e))
        lineas = esquina.split("\n")
        alto = int(32 * e) * len(lineas) + int(20 * e)
        dr.rectangle([int(24 * e), int(24 * e), int(430 * e), int(24 * e) + alto], fill=(20, 24, 30, 150))
        for k, l in enumerate(lineas):
            dr.text((int(38 * e), int(34 * e) + k * int(32 * e)), l, font=f, fill=(255, 255, 255, 255))
    return np.asarray(Image.alpha_composite(im, capa).convert("RGB"))


# ------------------------------------------------------------------ simulación con PLC emulado
class Escena:
    """Planta 3D + accionamiento + operador de puertas + PLC emulado, avanzada sin tiempo real."""

    def __init__(self, p, carga=225.0, friccion=None, kt=None, piso0=0, renderizar=True):
        self.p, self.h = p, p["edificio.altura_piso"]
        self.mundo = Mundo3D(p, renderizar=renderizar)
        self.mundo.colocar(piso0 * self.h, puerta_abierta=False)
        self.mundo.fijar_carga(carga)
        self.mundo.fijar_puerta(friccion if friccion is not None else p["puertas.friccion_rodillos"],
                                kt if kt is not None else p["puertas.motor_kt"])
        self.acc, self.op, self.plc = Accionamiento(p, carga), OperadorPuertas(p), PLCEmulado(p)
        self.op.x_ref = 0.0
        self.plc.estado = 1                       # reposo con puertas cerradas
        self.t, self.obstaculo, self.o = 0.0, False, None
        self.freno = None
        self.sat_max = False

    def avanzar(self, segundos):
        m = self.mundo
        for _ in range(int(round(segundos / m.dt))):
            if self.o is None or round(self.t / m.dt) % 25 == 0:
                s = sensores(m.z, m.v, m.x_puerta, self.p, self.obstaculo, False)
                self.o = self.plc.ciclo(0.05, s)
                m.llamadas(self.o["GVL_HMI.aSolicitud"])
                e = self.o["GVL_Ordenes.iEstado"]
                sub, baj = self.o["GVL_Ordenes.xOrdenSubir"], self.o["GVL_Ordenes.xOrdenBajar"]
                m.lamparas(k1=sub, k2=baj, cadena=True, fallo=e == 8)
                m.color_cabina("FALLO" if e == 8 else "EN SERVICIO")
            o = self.o
            f, freno = self.acc.paso(m.dt, m.z, m.v, o["GVL_Ordenes.iPisoDestino"] * self.h,
                                     o["GVL_Ordenes.xOrdenSubir"] or o["GVL_Ordenes.xOrdenBajar"])
            if freno != self.freno:
                m.freno(freno); self.freno = freno
            fd = self.op.paso(m.dt, m.x_puerta, float(m.d.qvel[m.va["j_hoja_izq"]]),
                              o["GVL_Ordenes.xOrdenAbrir"], o["GVL_Ordenes.xOrdenCerrar"], self.obstaculo)
            m.paso_fuerzas(f, fd)
            self.sat_max |= m.saturada()
            self.t += m.dt

    @property
    def estado(self):
        return ESTADOS[self.o["GVL_Ordenes.iEstado"]] if self.o else "REPOSO"

    def esquina(self):
        m = self.mundo
        return (f"Estado PLC: {self.estado}\nPiso {round(m.z / self.h)}   z = {m.z:5.2f} m\n"
                f"v = {m.v:5.2f} m/s   puerta {100 * m.x_puerta / self.op.carrera:3.0f} %")


# ------------------------------------------------------------------ fotos
def fotos(p, carpeta, ancho, alto, rotulos):
    """Una imagen por cámara, en el instante representativo de cada una."""
    salida = []
    for cam, desc in CAMARAS.items():
        esc = Escena(p, carga=300.0)
        if cam in ("puertas", "interior"):
            esc.plc.solicitud[2] = True
            esc.avanzar(0.1)
            while not (esc.estado == "APERTURA" and esc.mundo.x_puerta > 0.6 * esc.op.carrera):
                esc.avanzar(0.05)
                if esc.t > 40:
                    break
        else:                                         # en marcha, a media carrera de 0 → 5
            esc.plc.solicitud[5] = True
            esc.avanzar(0.1)
            while not (esc.estado == "MARCHA" and esc.mundo.z > 6.2):
                esc.avanzar(0.05)
                if esc.t > 40:
                    break
        img = esc.mundo.imagen(camara=cam, ancho=ancho, alto=alto)
        if rotulos:
            img = rotular(img, desc, f"cámara «{cam}»", esc.esquina())
        ruta = carpeta / f"foto_{cam}.png"
        _guardar_png(ruta, img)
        esc.mundo.cerrar()
        salida.append(str(ruta))
        print(f"  {ruta.name}", flush=True)
    return salida


def _guardar_png(ruta, img):
    from PIL import Image
    Image.fromarray(img).save(ruta, optimize=True)


# ------------------------------------------------------------------ clips
def _escritor(ruta, fps):
    import imageio.v2 as imageio
    return imageio.get_writer(ruta, fps=fps, codec="libx264", quality=8, macro_block_size=1)


def clip_viaje(p, ruta, ancho, alto, fps, rot, cam="seguimiento", titulo="Viaje de planta baja al piso 5", destino=5,
               duracion=24.0):
    esc = Escena(p, carga=225.0)
    esc.plc.solicitud[destino] = True
    with _escritor(ruta, fps) as w:
        for k in range(int(duracion * fps)):
            esc.avanzar(1 / fps)
            img = esc.mundo.imagen(camara=cam, ancho=ancho, alto=alto)
            w.append_data(rotular(img, titulo, f"cámara «{cam}», tiempo real, PLC emulado", esc.esquina()) if rot else img)
    esc.mundo.cerrar()


def clip_puertas(p, ruta, ancho, alto, fps, rot, edad):
    """Mismo ciclo de puertas con el operador nuevo y con el operador a `edad` años (lado a lado)."""
    from src.visualizacion.escenario import Escenario
    c = Escenario(semilla=7, edad_inicial_anios=edad).siguiente()
    esc_n = Escena(p, carga=150.0, piso0=1)
    esc_g = Escena(p, carga=150.0, piso0=1, friccion=c.friccion_puerta_N, kt=c.kt_puerta)
    for e in (esc_n, esc_g):
        e.plc.solicitud[1] = True
    medio = ancho // 2
    t_ab = {}
    with _escritor(ruta, fps) as w:
        for k in range(int(16 * fps)):
            for nombre, e in (("nueva", esc_n), ("gastada", esc_g)):
                e.avanzar(1 / fps)
                if nombre not in t_ab and e.estado == "PUERTA_ABIERTA":
                    t_ab[nombre] = round(e.t, 2)
            iz = esc_n.mundo.imagen(camara="puertas", ancho=medio, alto=alto)
            de = esc_g.mundo.imagen(camara="puertas", ancho=medio, alto=alto)
            if rot:
                iz = rotular(iz, "Operador nuevo", f"fricción {p['puertas.friccion_rodillos']:.0f} N · kt {p['puertas.motor_kt']:.3f}",
                             esc_n.esquina() + (f"\nabierta en {t_ab['nueva']:.2f} s" if "nueva" in t_ab else ""))
                de = rotular(de, f"Operador a {edad:g} años", f"fricción {c.friccion_puerta_N:.1f} N · kt {c.kt_puerta:.3f}",
                             esc_g.esquina() + (f"\nabierta en {t_ab['gastada']:.2f} s" if "gastada" in t_ab else "")
                             + ("\nmotor saturado" if esc_g.sat_max else ""))
            img = np.concatenate([iz, np.full((alto, 4, 3), 255, np.uint8), de], axis=1)[:, :ancho]
            w.append_data(img)
    for e in (esc_n, esc_g):
        e.mundo.cerrar()
    return {"edad_anios": edad, "friccion_N": round(c.friccion_puerta_N, 2), "kt": round(c.kt_puerta, 4),
            "t_hasta_puerta_abierta_s": t_ab, "saturada": esc_g.sat_max}


def clip_multicamara(p, ruta, ancho, alto, fps, rot):
    esc = Escena(p, carga=300.0)
    esc.plc.solicitud[4] = True
    cams = ["general", "seguimiento", "maquinas", "contrapeso"]
    a2, h2 = ancho // 2, alto // 2
    with _escritor(ruta, fps) as w:
        for k in range(int(22 * fps)):
            esc.avanzar(1 / fps)
            tiles = [esc.mundo.imagen(camara=c, ancho=a2, alto=h2) for c in cams]
            if rot:
                tiles = [rotular(t, CAMARAS[c].split(";")[0], f"«{c}»") for t, c in zip(tiles, cams)]
            img = np.concatenate([np.concatenate(tiles[:2], 1), np.concatenate(tiles[2:], 1)], 0)
            w.append_data(img)
    esc.mundo.cerrar()


def clip_obstaculo(p, ruta, ancho, alto, fps, rot):
    esc = Escena(p, carga=150.0, piso0=2)
    esc.plc.solicitud[2] = True
    with _escritor(ruta, fps) as w:
        for k in range(int(18 * fps)):
            esc.obstaculo = esc.estado == "CIERRE" and esc.t < 10.5 and esc.mundo.x_puerta < 0.3
            esc.avanzar(1 / fps)
            img = esc.mundo.imagen(camara="puertas", ancho=ancho, alto=alto)
            if rot:
                extra = "\nOBSTÁCULO: cortina de luz activa" if esc.obstaculo else ""
                img = rotular(img, "Obstáculo en el umbral: el PLC reabre la puerta",
                              "cámara «puertas», tiempo real, PLC emulado", esc.esquina() + extra)
            w.append_data(img)
    esc.mundo.cerrar()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--solo", choices=["fotos", "clips"])
    ap.add_argument("--clips", default="viaje,maquinas,puertas,multicamara,obstaculo")
    ap.add_argument("--ancho", type=int, default=1920)
    ap.add_argument("--alto", type=int, default=1080)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--edad-gastada", type=float, default=9.0)
    ap.add_argument("--sin-rotulo", action="store_true")
    ap.add_argument("--salida", default="results/B26_presentacion")
    a = ap.parse_args()
    p, _ = parametros.cargar()
    carpeta = Path(a.salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    rot = not a.sin_rotulo
    info = {"etiqueta_evidencia": "material de presentación con datos simulados (parámetros de escenario)",
            "argumentos": vars(a), "archivos": {}, "tiempos_s": {}}
    if a.solo in (None, "fotos"):
        t = time.time()
        print("Fotos:", flush=True)
        info["archivos"]["fotos"] = fotos(p, carpeta, a.ancho, a.alto, rot)
        info["tiempos_s"]["fotos"] = round(time.time() - t, 1)
    if a.solo in (None, "clips"):
        for nombre in a.clips.split(","):
            t = time.time()
            ruta = carpeta / f"clip_{nombre}.mp4"
            print(f"Clip {nombre} …", flush=True)
            if nombre == "viaje":
                clip_viaje(p, ruta, a.ancho, a.alto, a.fps, rot)
            elif nombre == "maquinas":
                clip_viaje(p, ruta, a.ancho, a.alto, a.fps, rot, cam="maquinas",
                           titulo="Sala de máquinas durante el viaje: contactor K1, freno y polea", duracion=16.0)
            elif nombre == "puertas":
                info["puertas"] = clip_puertas(p, ruta, a.ancho, a.alto, a.fps, rot, a.edad_gastada)
            elif nombre == "multicamara":
                clip_multicamara(p, ruta, a.ancho, a.alto, a.fps, rot)
            elif nombre == "obstaculo":
                clip_obstaculo(p, ruta, a.ancho, a.alto, a.fps, rot)
            else:
                print(f"  clip desconocido: {nombre}")
                continue
            info["archivos"][nombre] = str(ruta)
            info["tiempos_s"][nombre] = round(time.time() - t, 1)
            print(f"  {ruta.name}  ({info['tiempos_s'][nombre]} s)", flush=True)
    (carpeta / "presentacion.json").write_text(json.dumps(info, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"Listo: {carpeta.resolve()}")


if __name__ == "__main__":
    main()
