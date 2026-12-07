"""Grabador de pantalla para la evidencia en video de la cosimulación (B31).

Captura la pantalla principal del PC con Pillow (ImageGrab) y escribe un MP4 con
imageio-ffmpeg, a ritmo real: si una captura tarda más que el periodo, el cuadro
se repite para que el video conserve la duración real. Excluye la barra de
tareas, para no grabar notificaciones ajenas a la prueba.

Uso (desde la raíz del proyecto):
    py -m src.visualizacion.grabar_pantalla --segundos 360
Para detener antes de tiempo: crear el archivo results/B31_video/DETENER
(o cerrar la ventana de comandos; el video se cierra correctamente con Ctrl+C).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import time
from datetime import datetime
from pathlib import Path


def _dpi_real() -> None:
    """Pide a Windows coordenadas físicas para capturar a resolución completa."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segundos", type=float, default=360.0)
    ap.add_argument("--fps", type=float, default=8.0)
    ap.add_argument("--ancho", type=int, default=1600, help="ancho del video (px)")
    ap.add_argument("--recorte-inferior", type=float, default=0.06,
                    help="fracción inferior excluida (barra de tareas)")
    ap.add_argument("--salida", default="results/B31_video")
    a = ap.parse_args()

    _dpi_real()
    from PIL import ImageGrab
    import imageio.v2 as imageio
    import numpy as np

    carpeta = Path(a.salida)
    carpeta.mkdir(parents=True, exist_ok=True)
    detener = carpeta / "DETENER"
    if detener.exists():
        detener.unlink()
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta = carpeta / f"B31_cosimulacion_{marca}.mp4"

    prueba = ImageGrab.grab()
    W, H = prueba.size
    alto_util = int(H * (1.0 - a.recorte_inferior))
    ancho = a.ancho - a.ancho % 16
    alto = int(round(alto_util * ancho / W))
    alto -= alto % 16

    escritor = imageio.get_writer(str(ruta), fps=a.fps, codec="libx264",
                                  quality=7, macro_block_size=16)
    periodo = 1.0 / a.fps
    t0 = time.perf_counter()
    cuadros = 0
    print(f"Grabando {W}x{H} -> {ancho}x{alto} a {a.fps} fps durante {a.segundos:.0f} s en {ruta}")
    try:
        while True:
            ahora = time.perf_counter() - t0
            if ahora >= a.segundos or detener.exists():
                break
            img = ImageGrab.grab(bbox=(0, 0, W, alto_util)).resize((ancho, alto))
            arr = np.asarray(img.convert("RGB"))
            # mantener el ritmo real: escribir tantos cuadros como periodos transcurridos
            objetivo = int((time.perf_counter() - t0) / periodo) + 1
            while cuadros < objetivo:
                escritor.append_data(arr)
                cuadros += 1
            espera = cuadros * periodo - (time.perf_counter() - t0)
            if espera > 0:
                time.sleep(espera)
    except KeyboardInterrupt:
        pass
    finally:
        escritor.close()
    dur = time.perf_counter() - t0
    meta = {"video": ruta.name, "inicio": marca, "duracion_s": round(dur, 1),
            "cuadros": cuadros, "fps": a.fps, "resolucion_captura": [W, H],
            "resolucion_video": [ancho, alto]}
    (carpeta / f"B31_cosimulacion_{marca}.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
