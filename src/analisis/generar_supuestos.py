"""Genera docs/SUPUESTOS.md a partir de los archivos de configuración.

Así el registro de supuestos no se desincroniza de los valores que usa el modelo.
Uso: python -m src.analisis.generar_supuestos
"""
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]


def _filas_parametros():
    datos = yaml.safe_load((RAIZ / "config/parametros_caso.yaml").read_text(encoding="utf-8"))
    for seccion, contenido in datos.items():
        if not isinstance(contenido, dict):
            continue
        for clave, it in contenido.items():
            if isinstance(it, dict) and "valor" in it:
                yield seccion, clave, it["valor"], it.get("unidad", ""), it.get("origen", ""), it.get("nota", "")


def _filas_degradacion():
    datos = yaml.safe_load((RAIZ / "config/degradacion.yaml").read_text(encoding="utf-8"))
    for nombre, m in datos["mecanismos"].items():
        efectos = ", ".join(f"{k}={v}" for k, v in datos["efectos"].get(nombre, {}).items())
        yield nombre, m["conjunto"], m["reloj"], m["vida_media"], m["regularidad"], m["acelerador"], efectos, m.get("origen", ""), m.get("nota", "")


def main():
    l = ["# Registro de supuestos de escenario", "",
         "Generado automáticamente desde `config/parametros_caso.yaml` y `config/degradacion.yaml` "
         "(`python -m src.analisis.generar_supuestos`). No editar a mano: editar el YAML y regenerar.", "",
         "**Regla (guía §2.2):** un supuesto se declara antes de conocer resultados, no se presenta como promedio "
         "del sector y se somete a sensibilidad. Cuando un valor obtenga fuente, cambiar su `origen` a `manual` o "
         "`calculado` y registrar la ficha de evidencia en la matriz OE1.", "",
         "## Parámetros del caso", "",
         "| Sección | Parámetro | Valor | Unidad | Origen | Nota |", "|---|---|---|---|---|---|"]
    for f in _filas_parametros():
        l.append("| " + " | ".join(str(x) for x in f) + " |")
    l += ["", "## Mecanismos de degradación (proceso gamma)", "",
          "| Mecanismo | Conjunto | Reloj | Vida media | Regularidad | Acelerador | Efectos en la planta | Origen | Nota |",
          "|---|---|---|---|---|---|---|---|---|"]
    for f in _filas_degradacion():
        l.append("| " + " | ".join(str(x) for x in f) + " |")
    l += ["", "## Supuestos del modelo (no numéricos)", "",
          "- Tracción: aproximación de par y eficiencia; eficiencia del reductor igual en ambos sentidos; desbalance de cables despreciado; accionamiento no regenerativo (D-07).",
          "- Corriente externa estimada desde la potencia de red con tensión 220 V y factor de potencia 0,85 (energía estimada, guía §3.4).",
          "- Vibración y temperatura: firmas sintetizadas con amplitudes dependientes del daño; no es simulación espectral (D-07).",
          "- Planta emulada en el PLC (FB_PlantaEmulada): cabina a 1 m/s constante y puerta a 0,4/s, solo para pruebas de lógica (D-10).", ""]
    (RAIZ / "docs/SUPUESTOS.md").write_text("\n".join(l), encoding="utf-8")
    print("docs/SUPUESTOS.md")


if __name__ == "__main__":
    main()
