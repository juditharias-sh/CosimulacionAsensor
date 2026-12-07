"""Genera docs/matriz_OE1.xlsx: matriz trazable del OE1 (variables, modos de falla, restricciones de
seguridad y fuentes de información) a partir de los archivos versionados del repositorio.

Fuentes que lee: config/parametros_caso.yaml, config/degradacion.yaml, config/contrato_senales.yaml,
src/pronostico/modelos.py (indicador principal por mecanismo), results/B24_*/metricas_rul.csv.
Lo que no está en esos archivos (texto del modo de falla, decisión, restricción) se escribe aquí y se
justifica en docs/DECISIONES.md. Uso: python -m src.analisis.generar_matriz_oe1
"""
from __future__ import annotations

import csv
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

RAIZ = Path(__file__).resolve().parents[2]
FUENTE = "Arial"

SENAL = {  # indicador principal (src/pronostico/modelos.py INDICADOR) -> señal y sensor externos
    "vib_p90": ("Vibración RMS de la carcasa (p90 en crucero)", "sensor.vibracion_carcasa_rms", "Acelerómetro magnético en la carcasa del reductor"),
    "temp_reductor_C": ("Temperatura superficial del reductor", "sensor.temp_reductor", "Termopar o sensor de contacto en la carcasa"),
    "i_trac_crucero_A": ("Corriente RMS de tracción en crucero", "sensor.corriente_traccion_rms", "Pinza amperimétrica en la acometida del variador"),
    "retardo_km_ms": ("Retardo de cierre del contactor de marcha", "sensor.corriente_traccion_rms + sensor.evento_optico_viaje", "Pinza en la acometida + barrera óptica de arranque"),
    "i_puerta_rms_A": ("Corriente RMS del operador de puertas", "sensor.corriente_operador", "Pinza en la alimentación del operador (24 V)"),
    "t_apertura_s": ("Tiempo de apertura de la puerta", "sensor.evento_optico_puerta", "Barrera óptica en el umbral de la puerta"),
    "paradas_espurias": ("Paradas inesperadas por apertura de la cadena", "sensor.evento_optico_viaje", "Conteo óptico de paradas fuera de piso"),
}
INDICADOR = {"T01_engranajes": "vib_p90", "T02_aceite": "temp_reductor_C", "T03_rodamientos": "vib_p90",
             "T04_devanado": "i_trac_crucero_A", "T05_contactores": "retardo_km_ms",
             "P01_motor_puerta": "i_puerta_rms_A", "P02_correa": "t_apertura_s", "P03_rodillos": "i_puerta_rms_A",
             "P04_contacto_enclavamiento": "paradas_espurias"}
TEXTO = {  # componente, modo de falla, decisión de mantenimiento, restricción vinculada
    "T01_engranajes": ("Reductor: engranajes", "Desgaste y picado de dientes", "Sustituir/reparar reductor; pedido anticipado (repuesto costoso)", "R-01, R-04, R-11"),
    "T02_aceite": ("Reductor: aceite", "Aceite fuera de especificación (no es falla del reductor)", "Cambio de aceite programado por condición", "R-01, R-04, R-11"),
    "T03_rodamientos": ("Motor/reductor: rodamientos", "Fatiga y defecto de pista", "Sustituir rodamientos en parada programada", "R-01, R-04, R-11"),
    "T04_devanado": ("Motor de inducción: devanado", "Degradación del aislamiento, desbalance de corriente", "Rebobinado o cambio de motor; pedido anticipado", "R-01, R-04, R-11"),
    "T05_contactores": ("Contactores de marcha K1/K2", "Desgaste de contactos (aumento del retardo de cierre)", "Sustituir contactores; supervisión del PLC detecta la falta de confirmación", "R-04, R-05, R-11"),
    "P01_motor_puerta": ("Operador de puertas: motor DC", "Pérdida de constante de par", "Sustituir motor del operador", "R-02, R-03, R-04, R-11"),
    "P02_correa": ("Operador de puertas: correa", "Estiramiento/desgaste con choques", "Tensar o sustituir correa", "R-02, R-03, R-04, R-11"),
    "P03_rodillos": ("Puertas: rodillos y guías", "Aumento de fricción con choques", "Limpiar, ajustar o sustituir rodillos", "R-02, R-03, R-04, R-11"),
    "P04_contacto_enclavamiento": ("Puertas: contacto de enclavamiento", "Aperturas espurias de la cadena de seguridad", "Sustituir contacto; nunca se puentea la cadena", "R-01, R-02, R-04, R-11"),
}
ID = {"T01_engranajes": "T-01", "T02_aceite": "T-02", "T03_rodamientos": "T-03", "T04_devanado": "T-04",
      "T05_contactores": "T-05", "P01_motor_puerta": "P-01", "P02_correa": "P-02", "P03_rodillos": "P-03",
      "P04_contacto_enclavamiento": "P-04"}

RESTRICCIONES = [
    ("R-01", "La supervisión es externa: no se conecta al controlador ni al circuito de seguridad", "Sensores externos definidos en el contrato de señales (D-06, D-07)", "Revisión del contrato: ninguna señal de monitor llega al PLC", "config/contrato_senales.yaml", "Cumplida en el diseño"),
    ("R-02", "No hay marcha con la puerta sin confirmar cerrada", "Permiso de marcha con final de carrera de puerta cerrada (D-10)", "B23 T2 y monitor de invariantes", "docs/pruebas/B23_matriz_pruebas_plc.md", "Verificada 2/2"),
    ("R-03", "Un obstáculo en el cierre provoca reapertura y no cierre forzado", "FB de puertas con reintentos (D-10)", "B23 T3; B30 prueba 8", "docs/pruebas/B23_…; B30_…", "Verificada"),
    ("R-04", "El monitor predictivo y la HMI administrativa no escriben en el PLC", "Lectura OPC UA sin escrituras; uso=monitor sin acceso de escritura (D-20)", "Revisión de código (src/hmi_admin) y pruebas B28", "docs/pruebas/B28_tres_apps.md", "Verificada"),
    ("R-05", "Un contactor que no confirma corta la marcha", "Supervisión temporal de K1/K2 (500 ms)", "B23 T6 (detección 559 ms)", "docs/pruebas/B23_matriz_pruebas_plc.md", "Verificada 2/2"),
    ("R-06", "Un dato de planta caducado lleva a parada segura", "Caducidad por número de lote (500 ms)", "B23 T5 (detección 501 ms); B30 prueba 11", "docs/pruebas/B23_…; B30_…", "Verificada"),
    ("R-07", "Finales de carrera contradictorios llevan a FALLO con órdenes en FALSE", "Conflicto de finales en FB de puertas", "B23 T4 (falló en corrida 1, corregido, OK en corrida 2)", "docs/pruebas/B23_matriz_pruebas_plc.md", "Verificada tras corrección"),
    ("R-08", "Reconocer no borra causas presentes; reinicio con espera", "Alarmas enclavadas (D-10)", "B23 T7; B30 prueba 9", "docs/pruebas/B23_…; B30_…", "Verificada"),
    ("R-09", "Modo mantenimiento inmoviliza el ascensor y descarta solicitudes", "Estado MANTENIMIENTO del PLC", "B23 T8", "docs/pruebas/B23_matriz_pruebas_plc.md", "Verificada 2/2"),
    ("R-10", "Nunca órdenes opuestas, abrir y cerrar a la vez ni abrir en movimiento", "Enclavamientos fuera de la máquina de estados + monitor de invariantes", "Monitor de invariantes en todas las corridas B23", "docs/pruebas/B23_matriz_pruebas_plc.md", "Verificada"),
    ("R-11", "El daño verdadero del simulador no entra al monitor", "Columnas verdad_* solo para evaluación (D-14)", "Revisión de B24: entradas solo observables externos", "results/B24_*/manifiesto.json", "Cumplida en el diseño"),
    ("R-12", "Sobrerrecorrido de la cabina detiene el servicio y se señaliza", "Alarma bit 7 y lámpara en VIS_Fallas (D-21, D-23)", "Señalización revisada en B30; disparo no probado en B23", "docs/pruebas/B30_botonera_pilotos_fallas.md", "Parcial: falta prueba de disparo"),
]

OBSERVABILIDAD = [
    ("Corriente de tracción RMS", "Sí (sintética)", "Sí: pinza en la acometida", "Incluida (T-04, energía estimada)"),
    ("Vibración de carcasa", "Sí (sintética, sin espectro)", "Sí: acelerómetro externo", "Incluida (T-01, T-03)"),
    ("Temperatura del reductor", "Sí (sintética)", "Sí: sensor de contacto", "Incluida (T-02)"),
    ("Duración del viaje", "Sí", "Sí: barrera óptica", "Incluida como característica de tracción"),
    ("Retardo de cierre de contactor", "Sí", "Sí: pinza + evento óptico", "Incluida (T-05)"),
    ("Corriente del operador de puertas", "Sí (sintética)", "Sí: pinza 24 V", "Incluida (P-01, P-03)"),
    ("Tiempo de apertura de puertas", "Sí", "Sí: barrera óptica", "Incluida (P-02)"),
    ("Paradas espurias", "Sí", "Sí: conteo óptico", "Incluida (P-04)"),
    ("Variables internas del variador (par, flujo)", "No", "No sin intervenir el equipo", "Excluida"),
    ("Daño verdadero del simulador (verdad_*)", "Sí", "No (solo existe en simulación)", "Excluida del monitor; solo evaluación"),
    ("Datos Lenze (dataset público de motores)", "Descargado parcialmente", "No corresponde al equipo del caso", "No usada; se declara (B24 usa datos sintéticos)"),
]

FICHAS = [
    ("E-01", "Plazo de suministro de repuestos importados", "Consulta técnica informal no confidencial con un familiar que trabaja en el sector (rol genérico; sin empresa ni cliente)", "Repuestos de ascensores residenciales importados", "Plazo de repuesto (logistica.plazo_repuesto)", "Estimación de experiencia personal (no estadística)", "90 días como supuesto; sensibilidad 30/90/180 días en B29", "PENDIENTE: la autora completa fecha y temas tratados"),
    ("E-02", "Existencia de oferta comercial de monitoreo remoto", "Página pública de Schindler Colombia: Ahead RemoteMonitoring (guía técnica §2.1)", "Mercado colombiano, equipos del fabricante", "Acota el problema: no se afirma ausencia de monitoreo en el país", "Documento público", "Se usa solo para delimitar el aporte; sin cifras", "PENDIENTE: registrar fecha de consulta y enlace"),
    ("E-03", "Revisión anual obligatoria en Bogotá", "Acuerdo 470 de 2011 (Concejo de Bogotá); Resolución 092 de 2014 (FOPAE)", "Bogotá D. C.", "Restricción de no intervenir controlador ni cadena (R-01)", "Documento oficial", "Fundamenta la supervisión no invasiva", "Verificada 2026-12-07"),
    ("E-04", "Concentración de fallas en puertas", "Gęca et al. (2025), Applied Sciences 15(13) 7017, citando estudios previos", "Ascensores en general (no Colombia)", "Prioridad del conjunto de puertas (P-01 a P-04)", "Documento publicado", "Contexto; no se usa como parámetro", "Verificada 2026-12-07"),
]


def _yaml(nombre):
    return yaml.safe_load((RAIZ / "config" / nombre).read_text(encoding="utf-8"))


def _cobertura():
    carpetas = sorted((RAIZ / "results").glob("B24_nucleo_predictivo_*"))
    out = {}
    if carpetas:
        with (carpetas[-1] / "metricas_rul.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["modelo"] == "estado":
                    out[r["mecanismo"]] = float(r["danio_r2"])
    return out


def hoja(wb, titulo, cabeceras, filas, anchos, primera=False):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = titulo
    ws.append(cabeceras)
    for f in filas:
        ws.append(list(f))
    borde = Side(style="thin", color="BFBFBF")
    for fila in ws.iter_rows():
        for c in fila:
            c.font = Font(name=FUENTE, size=10, bold=c.row == 1, color="FFFFFF" if c.row == 1 else "000000")
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = Border(top=borde, bottom=borde, left=borde, right=borde)
            if c.row == 1:
                c.fill = PatternFill("solid", fgColor="1F4E79")
    for i, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = a
    ws.freeze_panes = "B2"
    ref = f"A1:{get_column_letter(len(cabeceras))}{len(filas) + 1}"
    t = Table(displayName=titulo.replace(" ", "_").replace("í", "i"), ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
    ws.add_table(t)
    return ws


def main():
    deg, caso, contrato = _yaml("degradacion.yaml"), _yaml("parametros_caso.yaml"), _yaml("contrato_senales.yaml")
    r2 = _cobertura()
    propietario = {"traccion": "Python (planta y degradación); contactores en FluidSIM; secuencia en CODESYS",
                   "puertas": "Python (planta y degradación); permisos en CODESYS"}
    filas = []
    for mec, m in deg["mecanismos"].items():
        comp, modo, decision, restr = TEXTO[mec]
        var, senal, sensor = SENAL[INDICADOR[mec]]
        calidad = f"Supuesto de escenario ({m['origen']})"
        evid = f"B24: R² del daño estimado = {r2[mec]:.2f} (datos sintéticos)" if mec in r2 else "B24"
        filas.append((ID[mec], m["conjunto"], comp, modo, mec, decision, var, senal, sensor,
                      "Pronóstico de RUL y decisión de pedido (monitor, solo lectura)", restr, m["reloj"],
                      propietario[m["conjunto"]], "config/degradacion.yaml; src/pronostico/modelos.py", calidad,
                      evid, "Implementado y evaluado (B24, B29)"))
    filas += [
        ("X-01", "transversal", "Canal de datos", "Dato caducado, congelado o perdido", "calidad del canal",
         "Descartar lecturas y llevar a parada segura", "Edad del último lote", "planta.id_lote / plc.id_lote_eco",
         "No aplica (diagnóstico del enlace)", "Diagnóstico del enlace", "R-06", "ejecución",
         "CODESYS (caducidad) y Python (lote)", "config/contrato_senales.yaml", "Diseño verificado", "B23 T5; B30 prueba 11", "Implementado"),
        ("X-02", "transversal", "Uso del ascensor", "No aplica", "utilización",
         "Escalar el reloj de exposición y el calendario", "Viajes, ciclos de puerta y maniobras", "GVL_HMI.udiViajes / udiCiclosPuerta / udiManiobrasKM",
         "Contadores del PLC leídos por OPC UA", "Reloj de exposición y HMI", "R-04", "calendario",
         "CODESYS (contadores)", "config/parametros_caso.yaml (uso)", "Supuesto de escenario (400 viajes/día)", "B28, B32", "Implementado"),
        ("X-03", "transversal", "Consumo de energía", "No aplica", "energía estimada",
         "Seguimiento del consumo; tracción y auxiliares por separado", "Energía de red por viaje + auxiliares en espera",
         "sensor.corriente_traccion_rms (energía estimada)", "Pinza en la acometida", "Indicador de la HMI administrativa",
         "R-01, R-04", "calendario", "Python (planta)", "results/B22_*/casos_traccion.csv; parametros_caso.yaml",
         "Estimación del modelo (no medición)", "B22 (balance de energía); B32 (HMI)", "Implementado"),
    ]
    wb = Workbook()
    hoja(wb, "Matriz OE1", ["ID", "Conjunto", "Componente", "Modo de falla", "Mecanismo", "Decisión de mantenimiento",
                            "Variable física", "Señal externa", "Sensor no invasivo", "Uso de la señal",
                            "Restricción vinculada", "Reloj de exposición", "Propietario del estado", "Fuente",
                            "Calidad del dato", "Nivel de evidencia", "Estado"], filas,
         [7, 11, 24, 28, 22, 30, 28, 30, 30, 26, 14, 14, 30, 30, 22, 30, 22], primera=True)
    hoja(wb, "Restricciones seguridad", ["ID", "Requisito", "Decisión de diseño", "Prueba", "Evidencia", "Estado"],
         RESTRICCIONES, [7, 45, 45, 40, 38, 24])
    hoja(wb, "Observabilidad", ["Característica", "Disponible en datos", "Observable externamente", "Decisión de inclusión"],
         OBSERVABILIDAD, [38, 26, 34, 40])
    hoja(wb, "Fichas de evidencia", ["ID", "Necesidad concreta", "Fuente", "Alcance", "Variable del modelo", "Calidad",
                                     "Tratamiento", "Estado"], FICHAS, [7, 32, 45, 28, 32, 26, 34, 30])
    param = []
    for sec, vals in caso.items():
        if isinstance(vals, dict):
            for k, v in vals.items():
                if isinstance(v, dict) and "valor" in v:
                    param.append((sec, k, v["valor"], v.get("unidad", ""), v.get("origen", ""), v.get("nota", "")))
    hoja(wb, "Ficha parametrica", ["Sección", "Parámetro", "Valor", "Unidad", "Origen", "Nota"], param, [14, 26, 10, 12, 12, 60])
    senales = [(s["nombre"], s["tipo"], s["unidad"], s["productor"], str(s["consumidor"]), s["periodo"], s["ante_perdida"], s["uso"])
               for s in contrato["senales"]]
    hoja(wb, "Contrato de senales", ["Señal", "Tipo", "Unidad", "Productor", "Consumidor", "Periodo (s)", "Ante pérdida", "Uso"],
         senales, [32, 8, 8, 11, 22, 10, 40, 16])
    salida = RAIZ / "docs" / "matriz_OE1.xlsx"
    wb.save(salida)
    print(f"{salida}: {len(filas)} filas en la matriz, {len(RESTRICCIONES)} restricciones")


if __name__ == "__main__":
    main()
