"""Costos de Autoland (COS-01…03, S13): costo por conversación MEDIDO + TCO a 3 años, ROI, recuperación, VAN y sensibilidad.

    python scripts/costos.py --medir     # corre conversaciones reales con el modelo y cuenta tokens y tiempos
    python scripts/costos.py             # genera docs/costos/autoland_costos.xlsx con la última medición

Método de S13: «tokens × tarifa + tiempo de cómputo + datos». Toda cifra que no sale de la medición es un SUPUESTO y
está escrita en la hoja «Supuestos» con su justificación; las demás hojas solo tienen fórmulas que apuntan a ella, así
que cambiar un supuesto recalcula todo. Las tarifas de AWS son las publicadas a la fecha indicada y deben verificarse en
la calculadora de precios antes de presentar una cotización.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
MEDICION = ROOT / "reportes" / "costos" / "medicion.json"
SALIDA = ROOT / "docs" / "costos" / "autoland_costos.xlsx"

CONVERSACIONES = {  # tipo -> turnos (uso real: lo que más se repite en una concesionaria)
    "reserva_confirmada": ["Hola, quiero reservar un Tucson en Lima", "sí, confirmo"],
    "reserva_con_descuento_jefe": ["quiero reservar un Corolla en Trujillo con 8% de descuento", "/rol jefe", "apruebo",
                                   "/rol cliente", "sí, confirmo"],
    "credito_completo": ["Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla en Trujillo con "
                         "inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt"],
    "consulta_horario": ["¿cuál es el horario de atención?"],
    "consulta_recomendacion": ["recomiéndame un auto para mi familia de 5"],
    "simulacion": ["¿cuánto pagaría al mes por un Corolla a 48 meses con 20 mil de inicial?"],
}


def medir() -> None:
    from simular_clientes import preparar_entorno

    preparar_entorno(False)
    os.environ["CORREO_OBLIGATORIO"] = "0"
    from langchain_core.callbacks import BaseCallbackHandler

    from autoland.chat import responder
    from autoland.llm import get_llm
    from autoland.tools import crm

    class Contador(BaseCallbackHandler):
        def __init__(self):
            self.entrada = self.salida = self.llamadas = 0

        def on_llm_end(self, response, **kw):
            for gens in response.generations or []:
                for g in gens:
                    u = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                    self.entrada += int(u.get("input_tokens") or 0)
                    self.salida += int(u.get("output_tokens") or 0)
                    self.llamadas += 1

    contador = Contador()
    llm = get_llm()
    llm.callbacks = [contador]
    resultados = {}
    for tipo, turnos in CONVERSACIONES.items():
        crm.reset()
        antes = (contador.entrada, contador.salida, contador.llamadas)
        t0 = time.time()
        turnos_cliente = 0
        for i, t in enumerate(turnos):
            responder(f"costo-{tipo}", t)
            turnos_cliente += not t.startswith("/")
        resultados[tipo] = {"turnos": turnos_cliente, "segundos": round(time.time() - t0, 1),
                            "tokens_entrada": contador.entrada - antes[0], "tokens_salida": contador.salida - antes[1],
                            "llamadas_llm": contador.llamadas - antes[2]}
        print(f"{tipo:28} {resultados[tipo]}")
    MEDICION.parent.mkdir(parents=True, exist_ok=True)
    MEDICION.write_text(json.dumps({"fecha": datetime.now().isoformat(timespec="seconds"), "modelo": "AutolandLLM 3B (Ollama)",
                                    "conversaciones": resultados}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Medición guardada en", MEDICION)


# ---------------- supuestos (cada uno con su justificación) ----------------
SUPUESTOS = [
    # (clave, valor, unidad, justificación)
    ("Tipo de cambio", 3.75, "S/ por US$", "Constante del proyecto (domain.TIPO_CAMBIO)"),
    ("Concesionarias año 1", 3, "tenants", "Demo: Autoland Norte, Motor Andino, Rueda Segura (organizacion.md)"),
    ("Concesionarias año 2", 6, "tenants", "Supuesto comercial: se duplica con referidos"),
    ("Concesionarias año 3", 10, "tenants", "Supuesto comercial"),
    ("Consultas de reserva por concesionaria al mes", 600, "conversaciones", "organizacion.md §5 (concesionaria mediana)"),
    ("Solicitudes de crédito por concesionaria al mes", 120, "conversaciones", "organizacion.md §5"),
    ("Consultas generales por concesionaria al mes", 900, "conversaciones", "Supuesto: 1.5 por consulta de reserva"),
    ("Investigaciones del Analista por concesionaria al mes", 40, "ejecuciones", "Supuesto: 2 por día hábil"),
    ("Tokens por ejecución del Analista", 40000, "tokens", "Presupuesto máximo del freno 2 (peor caso medido: lo agota)"),
    ("SageMaker ml.g5.xlarge (tiempo real)", 1.408, "US$/hora", "Tarifa pública us-east-1 (dic-2026, verificar); siempre encendido"),
    ("Horas al mes", 730, "horas", "24 × 365 / 12"),
    ("Claude Haiku 4.5 · entrada (opcional, Analista)", 1.00, "US$/millón tokens", "Tarifa pública de Bedrock (verificar)"),
    ("Claude Haiku 4.5 · salida (opcional, Analista)", 5.00, "US$/millón tokens", "Tarifa pública de Bedrock (verificar)"),
    ("Usar Bedrock para el Analista (1 = sí)", 0, "0/1", "Decisión del equipo: modelo local (0)"),
    ("AgentCore Runtime · vCPU", 0.0895, "US$/vCPU-hora", "Tarifa pública (solo mientras procesa)"),
    ("AgentCore Runtime · memoria", 0.00945, "US$/GB-hora", "Tarifa pública (solo mientras procesa)"),
    ("vCPU y GB por invocación", 1, "vCPU / 2 GB", "Supuesto del contenedor"),
    ("Aurora Serverless v2", 0.12, "US$/ACU-hora", "Tarifa pública; mínimo 0.5 ACU siempre encendido"),
    ("ACU promedio", 1, "ACU", "Supuesto: 0.5 en reposo, picos de 2"),
    ("S3 + Textract + SES por conversación de crédito", 0.004, "US$", "2 páginas OCR (US$1.5/1000) + 3 correos + almacenamiento"),
    ("API Gateway + Lambda + CloudFront + Cognito + Secrets + EventBridge", 25, "US$/mes", "Uso bajo; Cognito y CloudFront en capa gratuita"),
    ("CloudWatch por concesionaria", 6, "US$/mes", "≈ 10 GB de registros/mes + alarmas"),
    ("Costo hora ingeniero (equipo)", 15, "US$/hora", "≈ S/ 56/h, ingeniero junior en Perú"),
    ("Horas de implementación", 720, "horas", "Diseño 160 + datos y QLoRA 120 + integración 240 + IaC 80 + pruebas 120"),
    ("Cómputo de entrenamiento (Colab Pro, 3 meses)", 30, "US$", "Lo usado en la iteración 1"),
    ("Datos: anonimizar y curar conversaciones reales", 40, "horas", "Costo oculto 1 (S13)"),
    ("Gestión del cambio por concesionaria", 16, "horas", "Costo oculto 3: capacitación y acompañamiento"),
    ("Integración con el CRM legado por concesionaria", 40, "horas", "Costo oculto 4"),
    ("Contingencia de implementación", 0.15, "%", "Riesgo de proyecto"),
    ("Operación: mantenimiento de agentes", 15, "horas/mes", "Cambios de reglas de negocio"),
    ("Operación: soporte a usuarios", 10, "horas/mes", "Formación de nuevos usuarios"),
    ("Operación: revisión humana muestral", 8, "horas/mes", "Salidas críticas y red team"),
    ("Operación: FinOps y deriva", 2, "horas/mes", "Etiquetado y revisión de factura"),
    ("Operación: reentrenamiento trimestral", 16, "horas/trimestre", "Datos nuevos + QLoRA en Colab"),
    ("Suscripción por concesionaria", 3000, "S/ al mes", "Precio propuesto de la plataforma"),
    ("Adopción interna año 1 (concesionaria)", 6000, "S/", "Capacitación y ajustes de su política"),
    ("Minutos de asesor por consulta sin automatizar", 25, "min", "organizacion.md §5"),
    ("Minutos de analista por expediente sin automatizar", 90, "min", "organizacion.md §5"),
    ("% de consultas que resuelve el sistema sin asesor", 0.70, "%", "Batería: 75/75 sin fallas; HITL solo en excepciones"),
    ("% de expedientes que arma el sistema sin analista", 0.60, "%", "Monto crítico y baja confianza van al analista"),
    ("Costo hora asesor comercial", 18, "S/ por hora", "Sueldo + cargas, concesionaria mediana"),
    ("Costo hora analista de créditos", 22, "S/ por hora", "Sueldo + cargas"),
    ("Menos errores y retrabajo (dobles reservas, expedientes incompletos)", 1000, "S/ al mes", "Estimación conservadora"),
    ("Recuperación efectiva (base)", 0.50, "%", "S13: solo la mitad de la hora liberada se reasigna de verdad"),
    ("Tasa de descuento (VAN)", 0.12, "%", "S13"),
]


def excel() -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    med = json.loads(MEDICION.read_text(encoding="utf-8")) if MEDICION.exists() else None
    wb = Workbook()
    negrita, titulo = Font(bold=True), Font(bold=True, size=14)
    relleno_sup = PatternFill("solid", fgColor="FFF4D6")
    relleno_med = PatternFill("solid", fgColor="E3F1E3")

    # ---- Supuestos ----
    ws = wb.active
    ws.title = "Supuestos"
    ws["A1"], ws["A1"].font = "Supuestos (amarillo) y mediciones (verde): todo lo demás son fórmulas", titulo
    ws.append([])
    ws.append(["Supuesto", "Valor", "Unidad", "Justificación / fuente"])
    for c in ws[3]:
        c.font = negrita
    ref = {}
    for clave, valor, unidad, just in SUPUESTOS:
        ws.append([clave, valor, unidad, just])
        fila = ws.max_row
        ws.cell(fila, 2).fill = relleno_sup
        if unidad == "%":
            ws.cell(fila, 2).number_format = "0%"
        ref[clave] = f"Supuestos!$B${fila}"
    ws.append([])
    ws.append(["Medición con el modelo real", "", "", f"{med['modelo']} · {med['fecha']}" if med else "sin medición: ejecuta --medir"])
    ws.cell(ws.max_row, 1).font = negrita
    medidas = {}
    if med:
        conv = med["conversaciones"]
        tot_in = sum(c["tokens_entrada"] for c in conv.values())
        tot_out = sum(c["tokens_salida"] for c in conv.values())
        n = len(conv)
        for clave, valor, unidad in [("Tokens de entrada por conversación (promedio medido)", round(tot_in / n), "tokens"),
                                     ("Tokens de salida por conversación (promedio medido)", round(tot_out / n), "tokens"),
                                     ("Segundos de cómputo por conversación (promedio medido)",
                                      round(sum(c["segundos"] for c in conv.values()) / n, 1), "s")]:
            ws.append([clave, valor, unidad, "reportes/costos/medicion.json"])
            ws.cell(ws.max_row, 2).fill = relleno_med
            medidas[clave] = f"Supuestos!$B${ws.max_row}"
        ws.append([])
        ws.append(["Detalle de la medición", "Turnos", "Tokens entrada", "Tokens salida", "Llamadas LLM", "Segundos"])
        for c in ws[ws.max_row]:
            c.font = negrita
        for tipo, c in conv.items():
            ws.append([tipo, c["turnos"], c["tokens_entrada"], c["tokens_salida"], c["llamadas_llm"], c["segundos"]])
    else:
        for clave, valor in [("Tokens de entrada por conversación (promedio medido)", 6000),
                             ("Tokens de salida por conversación (promedio medido)", 400),
                             ("Segundos de cómputo por conversación (promedio medido)", 20)]:
            ws.append([clave, valor, "estimado", "sin medición"])
            medidas[clave] = f"Supuestos!$B${ws.max_row}"
    for col, w in zip("ABCDEF", (62, 14, 18, 70, 14, 12)):
        ws.column_dimensions[col].width = w
    R, M = ref, medidas

    # ---- Costo por conversación y nube mensual ----
    nb = wb.create_sheet("Nube mensual")
    nb["A1"], nb["A1"].font = "Capa 1 · plataforma y modelo (US$ al mes, año 1)", titulo
    conv_mes = (f"({R['Concesionarias año 1']}*({R['Consultas de reserva por concesionaria al mes']}+"
                f"{R['Solicitudes de crédito por concesionaria al mes']}+{R['Consultas generales por concesionaria al mes']}))")
    filas = [
        ("Conversaciones al mes (todas las concesionarias)", f"={conv_mes}", "0"),
        ("Modelo propio en SageMaker (siempre encendido, compartido)", f"={R['SageMaker ml.g5.xlarge (tiempo real)']}*{R['Horas al mes']}", "#,##0.00"),
        ("Analista en Bedrock (si se activa)", f"={R['Usar Bedrock para el Analista (1 = sí)']}*{R['Concesionarias año 1']}*"
         f"{R['Investigaciones del Analista por concesionaria al mes']}*{R['Tokens por ejecución del Analista']}/1000000*"
         f"({R['Claude Haiku 4.5 · entrada (opcional, Analista)']}*0.9+{R['Claude Haiku 4.5 · salida (opcional, Analista)']}*0.1)", "#,##0.00"),
        ("AgentCore Runtime (solo mientras procesa)", f"=B3*{M['Segundos de cómputo por conversación (promedio medido)']}/3600*"
         f"{R['vCPU y GB por invocación']}*({R['AgentCore Runtime · vCPU']}+2*{R['AgentCore Runtime · memoria']})", "#,##0.00"),
        ("Aurora Serverless v2", f"={R['Aurora Serverless v2']}*{R['ACU promedio']}*{R['Horas al mes']}", "#,##0.00"),
        ("S3 + Textract + SES (créditos)", f"={R['Concesionarias año 1']}*{R['Solicitudes de crédito por concesionaria al mes']}*"
         f"{R['S3 + Textract + SES por conversación de crédito']}", "#,##0.00"),
        ("API Gateway, Lambda, CloudFront, Cognito, Secrets, EventBridge", f"={R['API Gateway + Lambda + CloudFront + Cognito + Secrets + EventBridge']}", "#,##0.00"),
        ("CloudWatch (log group por concesionaria)", f"={R['CloudWatch por concesionaria']}*{R['Concesionarias año 1']}", "#,##0.00"),
        ("Total nube al mes (US$)", "=SUM(B4:B10)", "#,##0.00"),
        ("Costo por conversación (US$)", "=B11/B3", "0.0000"),
        ("Tokens medidos por conversación (entrada + salida)", f"={M['Tokens de entrada por conversación (promedio medido)']}+"
         f"{M['Tokens de salida por conversación (promedio medido)']}", "#,##0"),
        ("Referencia: mismo volumen con Claude Haiku en vez del modelo propio (US$/mes)",
         f"=B3*({M['Tokens de entrada por conversación (promedio medido)']}*{R['Claude Haiku 4.5 · entrada (opcional, Analista)']}+"
         f"{M['Tokens de salida por conversación (promedio medido)']}*{R['Claude Haiku 4.5 · salida (opcional, Analista)']})/1000000", "#,##0.00"),
    ]
    nb.append([])
    for i, (et, f, fmt) in enumerate(filas, start=3):
        nb.cell(i, 1, et)
        c = nb.cell(i, 2, f)
        c.number_format = fmt
    for r in (11, 12):
        nb.cell(r, 1).font = nb.cell(r, 2).font = negrita
    nb.column_dimensions["A"].width = 78
    nb.column_dimensions["B"].width = 16

    # ---- TCO a 3 años (plataforma) ----
    tc = wb.create_sheet("TCO 3 años")
    tc["A1"], tc["A1"].font = "TCO a tres años de la plataforma (US$) · tres capas + costos ocultos", titulo
    tc.append([])
    tc.append(["Partida", "Año 0 (implementación)", "Año 1", "Año 2", "Año 3", "Total"])
    for c in tc[3]:
        c.font = negrita
    h = R["Costo hora ingeniero (equipo)"]
    escala = {1: R["Concesionarias año 1"], 2: R["Concesionarias año 2"], 3: R["Concesionarias año 3"]}
    partidas = [
        ("Implementación: horas del equipo", f"={R['Horas de implementación']}*{h}", None),
        ("Implementación: cómputo de entrenamiento", f"={R['Cómputo de entrenamiento (Colab Pro, 3 meses)']}", None),
        ("Oculto: datos (anonimizar y curar)", f"={R['Datos: anonimizar y curar conversaciones reales']}*{h}", None),
        ("Oculto: gestión del cambio (por concesionaria nueva)", None,
         lambda a: f"=({escala[a]}-{escala[a - 1] if a > 1 else 0})*{R['Gestión del cambio por concesionaria']}*{h}"),
        ("Oculto: integración con CRM legado (por concesionaria nueva)", None,
         lambda a: f"=({escala[a]}-{escala[a - 1] if a > 1 else 0})*{R['Integración con el CRM legado por concesionaria']}*{h}"),
        ("Contingencia de implementación", "=SUM(B4:B6)*" + R["Contingencia de implementación"], None),
        # fijo (modelo propio, Aurora, servicios base) + lo que escala con cada concesionaria (runtime, Bedrock, S3, logs)
        ("Nube (capa 1): fijo + por concesionaria", None,
         lambda a: f"=(('Nube mensual'!B4+'Nube mensual'!B7+'Nube mensual'!B9)+('Nube mensual'!B5+'Nube mensual'!B6+"
                   f"'Nube mensual'!B8+'Nube mensual'!B10)/{R['Concesionarias año 1']}*{escala[a]})*12"),
        ("Operación: mantenimiento, soporte, revisión, FinOps", None,
         lambda a: f"=({R['Operación: mantenimiento de agentes']}+{R['Operación: soporte a usuarios']}+"
                   f"{R['Operación: revisión humana muestral']}+{R['Operación: FinOps y deriva']})*12*{h}"),
        ("Operación: reentrenamiento trimestral", None, lambda a: f"={R['Operación: reentrenamiento trimestral']}*4*{h}+40"),
    ]
    for i, (et, anio0, anual) in enumerate(partidas, start=4):
        tc.cell(i, 1, et)
        tc.cell(i, 2, anio0 if anio0 else 0)
        for a in (1, 2, 3):
            tc.cell(i, 2 + a, anual(a) if anual else 0)
        tc.cell(i, 6, f"=SUM(B{i}:E{i})")
    fin = 3 + len(partidas)
    tc.cell(fin + 1, 1, "TCO total").font = negrita
    for col in range(2, 7):
        letra = get_column_letter(col)
        c = tc.cell(fin + 1, col, f"=SUM({letra}4:{letra}{fin})")
        c.font = negrita
    tc.cell(fin + 3, 1, "Participación de la nube en el TCO")
    tc.cell(fin + 3, 2, f"=SUM(C10:E10)/F{fin + 1}").number_format = "0%"
    for r in tc.iter_rows(min_row=4, max_row=fin + 1, min_col=2, max_col=6):
        for c in r:
            c.number_format = "#,##0"
    tc.column_dimensions["A"].width = 58
    for col in "BCDEF":
        tc.column_dimensions[col].width = 18

    # ---- ROI del cliente (una concesionaria) con sensibilidad ----
    ro = wb.create_sheet("ROI concesionaria")
    ro["A1"], ro["A1"].font = "ROI de una concesionaria mediana (S/) · beneficio directo con recuperación efectiva", titulo
    ro.append([])
    lineas = [
        ("Horas de asesor liberadas al año", f"={R['Consultas de reserva por concesionaria al mes']}*12*"
         f"{R['Minutos de asesor por consulta sin automatizar']}/60*{R['% de consultas que resuelve el sistema sin asesor']}"),
        ("Valor de esas horas", f"=B3*{R['Costo hora asesor comercial']}"),
        ("Horas de analista liberadas al año", f"={R['Solicitudes de crédito por concesionaria al mes']}*12*"
         f"{R['Minutos de analista por expediente sin automatizar']}/60*{R['% de expedientes que arma el sistema sin analista']}"),
        ("Valor de esas horas", f"=B5*{R['Costo hora analista de créditos']}"),
        ("Menos errores y retrabajo al año", f"={R['Menos errores y retrabajo (dobles reservas, expedientes incompletos)']}*12"),
        ("Beneficio bruto anual", "=B4+B6+B7"),
        ("Suscripción anual", f"={R['Suscripción por concesionaria']}*12"),
        ("Adopción interna (solo año 1)", f"={R['Adopción interna año 1 (concesionaria)']}"),
    ]
    for i, (et, f) in enumerate(lineas, start=3):
        ro.cell(i, 1, et)
        ro.cell(i, 2, f).number_format = "#,##0"
    ro.cell(8, 1).font = ro.cell(8, 2).font = negrita
    ro.cell(12, 1, "Escenario").font = negrita
    for j, (nombre, pct) in enumerate([("Conservador", 0.30), ("Base", f"={R['Recuperación efectiva (base)']}"), ("Optimista", 0.65)], start=2):
        col = get_column_letter(j)
        ro.cell(12, j, nombre).font = negrita
        ro.cell(13, j, pct).number_format = "0%"
        ro.cell(14, j, f"=$B$8*{col}13").number_format = "#,##0"
        ro.cell(15, j, f"=({col}14-$B$9-$B$10)/($B$9+$B$10)").number_format = "0%"
        ro.cell(16, j, f"=($B$9+$B$10)/({col}14/12)").number_format = "0.0"
        ro.cell(17, j, f"=-$B$10+NPV({R['Tasa de descuento (VAN)']},{col}14-$B$9,{col}14-$B$9,{col}14-$B$9)").number_format = "#,##0"
    for i, et in enumerate(["Recuperación efectiva", "Beneficio neto anual", "ROI año 1", "Recuperación (meses)",
                            "VAN 3 años al 12 %"], start=13):
        ro.cell(i, 1, et)
    ro.cell(18, 1, "Suscripción mensual que deja el ROI del año 1 en 0 % (S/)")
    for j in (2, 3, 4):
        col = get_column_letter(j)
        ro.cell(18, j, f"=({col}14-$B$10)/12").number_format = "#,##0"
    ro.cell(19, 1, "Beneficio estratégico (no se suma al ROI, S13): atención 24/7, escalabilidad sin aumentar planilla, "
                   "decisiones con datos del tablero y del Analista.").alignment = Alignment(wrap_text=True)
    ro.column_dimensions["A"].width = 60
    for col in "BCD":
        ro.column_dimensions[col].width = 16

    # ---- Plataforma (proveedor) ----
    pl = wb.create_sheet("Plataforma")
    pl["A1"], pl["A1"].font = "Rentabilidad de la plataforma (US$) · ingresos por suscripción vs TCO", titulo
    pl.append([])
    pl.append(["", "Año 0", "Año 1", "Año 2", "Año 3"])
    for c in pl[3]:
        c.font = negrita
    pl.cell(4, 1, "Ingresos por suscripción")
    pl.cell(4, 2, 0)
    for a in (1, 2, 3):
        pl.cell(4, 2 + a, f"={escala[a]}*{R['Suscripción por concesionaria']}*12/{R['Tipo de cambio']}")
    pl.cell(5, 1, "Costos (TCO del año)")
    for col in "BCDE":
        pl.cell(5, "BCDE".index(col) + 2, f"='TCO 3 años'!{col}{fin + 1}")
    pl.cell(6, 1, "Flujo neto").font = negrita
    for col in "BCDE":
        pl.cell(6, "BCDE".index(col) + 2, f"={col}4-{col}5").font = negrita
    pl.cell(8, 1, "VAN al 12 % (3 años)")
    pl.cell(8, 2, f"=B6+NPV({R['Tasa de descuento (VAN)']},C6,D6,E6)")
    pl.cell(9, 1, "ROI acumulado a 3 años")
    pl.cell(9, 2, "=SUM(C4:E4)/SUM(B5:E5)-1").number_format = "0%"
    pl.cell(10, 1, "Margen del año 3")
    pl.cell(10, 2, "=E6/E4").number_format = "0%"
    for r in pl.iter_rows(min_row=4, max_row=8, min_col=2, max_col=5):
        for c in r:
            if c.number_format == "General":
                c.number_format = "#,##0"
    pl.column_dimensions["A"].width = 34
    for col in "BCDE":
        pl.column_dimensions[col].width = 16

    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    wb.save(SALIDA)
    print("Libro de costos:", SALIDA)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--medir", action="store_true")
    a = ap.parse_args()
    if a.medir:
        medir()
    excel()
