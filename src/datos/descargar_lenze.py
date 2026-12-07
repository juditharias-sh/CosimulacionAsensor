"""Descarga Lenze-GD (Zenodo 11162448) a data/originales/, verifica MD5 e inventaria el zip.

Fuente: https://zenodo.org/records/11162448 — Lenze SE, "Lenze Gearmotor Degradation Dataset
(Lenze-GD)", versión 1.0 (2024). Licencia CC BY-NC 4.0: uso académico no comercial; citar el
dataset y el artículo https://doi.org/10.36001/phme.2024.v8i1.4075. NO se versiona en Git.

Salidas:
  data/originales/Lenze-GD.zip
  data/catalogo/lenze_descarga.log      progreso, MD5 obtenido y esperado
  data/catalogo/lenze_contenido.txt     lista de archivos del zip (nombre, tamaño)

Uso (desde la carpeta raíz del proyecto):  py src/datos/descargar_lenze.py
"""
import hashlib
import time
import urllib.request
import zipfile
from pathlib import Path

URL = "https://zenodo.org/records/11162448/files/Lenze-GD.zip?download=1"
MD5_ESPERADO = "cae3faef8947557f79a2c1b549324ea5"
RAIZ = Path(__file__).resolve().parents[2]
DESTINO = RAIZ / "data" / "originales" / "Lenze-GD.zip"
CATALOGO = RAIZ / "data" / "catalogo"


def log(msg: str):
    CATALOGO.mkdir(parents=True, exist_ok=True)
    linea = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(linea, flush=True)
    with open(CATALOGO / "lenze_descarga.log", "a", encoding="utf-8") as f:
        f.write(linea + "\n")


def md5(ruta: Path) -> str:
    h = hashlib.md5()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(8 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _tamano_total() -> int:
    req = urllib.request.Request(URL, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as r:
        return int(r.headers.get("Content-Length", 0))


def descargar(max_intentos: int = 200):
    """Descarga reanudable (cabecera Range). El servidor puede cortar la conexión sin error; en ese
    caso se reanuda desde el último byte. El .zip solo se crea si el MD5 coincide."""
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    if DESTINO.exists() and md5(DESTINO) == MD5_ESPERADO:
        log("Ya existe una copia íntegra; no se descarga de nuevo.")
        return
    tmp = DESTINO.with_suffix(".zip.part")
    if DESTINO.exists() and not tmp.exists():
        DESTINO.replace(tmp)  # copia truncada de un intento anterior: se reanuda desde ella
        log("Se reanuda desde la copia truncada del intento anterior.")
    total = _tamano_total()
    log(f"Inicio/reanudación: {URL}  (tamaño {total/1e9:.2f} GB)")
    for intento in range(1, max_intentos + 1):
        hecho = tmp.stat().st_size if tmp.exists() else 0
        if total and hecho >= total:
            break
        req = urllib.request.Request(URL, headers={"Range": f"bytes={hecho}-"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "ab") as f:
                if hecho and r.status != 206:
                    log("El servidor no aceptó reanudar; se reinicia desde cero.")
                    f.truncate(0)
                    hecho = 0
                t0, leido, siguiente = time.time(), 0, 0
                while True:
                    bloque = r.read(4 << 20)
                    if not bloque:
                        break
                    f.write(bloque)
                    leido += len(bloque)
                    if leido >= siguiente:
                        vel = leido / max(time.time() - t0, 1e-3) / 1e6
                        log(f"{(hecho + leido)/1e9:.2f} / {total/1e9:.2f} GB  ({vel:.1f} MB/s, intento {intento})")
                        siguiente += 250 << 20
        except Exception as e:
            log(f"Corte en intento {intento}: {e!r}; se reanuda en 10 s")
            time.sleep(10)
    if tmp.stat().st_size < total:
        raise RuntimeError(f"Descarga incompleta tras {max_intentos} intentos")
    obtenido = md5(tmp)
    ok = obtenido == MD5_ESPERADO
    log(f"MD5 obtenido {obtenido} | esperado {MD5_ESPERADO} | {'OK' if ok else 'NO COINCIDE'}")
    if not ok:
        raise RuntimeError("MD5 no coincide; se conserva el .part para diagnóstico")
    tmp.replace(DESTINO)


def inventariar():
    with zipfile.ZipFile(DESTINO) as z:
        filas = [f"{i.file_size}\t{i.filename}" for i in z.infolist()]
    (CATALOGO / "lenze_contenido.txt").write_text("\n".join(filas), encoding="utf-8")
    log(f"Inventario: {len(filas)} entradas en el zip -> data/catalogo/lenze_contenido.txt")


if __name__ == "__main__":
    try:
        descargar()
        inventariar()
        log("FIN OK")
    except Exception as e:  # se registra para diagnóstico remoto
        log(f"ERROR: {e!r}")
        raise
