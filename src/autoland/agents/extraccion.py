"""Extracción estructurada: LLM ajustado (Llama 3.2 3B + QLoRA) con respaldo de reglas.

Estrategia: el LLM propone un objeto tipado (cadena LCEL con salida estructurada Pydantic,
ver llm/esquemas.py); cada campo se valida además contra el catálogo/rangos y, si no es
válido o falta, se usa el valor de las reglas (regex). Así el flujo nunca depende de una
alucinación del modelo.
"""
from __future__ import annotations

import difflib
import json
import re

from autoland.domain import nombres_modelos, sedes
from autoland.llm import estructurado, prompts
from autoland.llm.esquemas import ConsultaReserva, DocumentoExtraido, SolicitudCredito
from autoland.textutil import norm
from autoland.tools import documentos

_MODELOS_NORM = {re.sub(r"[\s\-]", "", norm(m)): m for m in nombres_modelos()}
_STOP = {"y", "con", "mi", "dni", "quiero", "gano", "de", "para", "el", "la", "un", "una", "necesito", "tengo",
         "busco", "deseo", "me", "por", "ingreso", "sueldo", "adjunto"}


# ---------------- utilidades ----------------
def _propuesta(system: str, texto: str, esquema) -> dict:
    """Propuesta del LLM como dict (solo los campos que validaron en el esquema Pydantic)."""
    obj = estructurado(system, texto, esquema)
    return obj.model_dump(exclude_none=True) if obj is not None else {}


def modelo_valido(valor) -> str | None:
    if not valor:
        return None
    k = re.sub(r"[\s\-]", "", norm(str(valor)))
    if k in _MODELOS_NORM:
        return _MODELOS_NORM[k]
    m = difflib.get_close_matches(k, list(_MODELOS_NORM), n=1, cutoff=0.8)
    return _MODELOS_NORM[m[0]] if m else None


def sede_valida(valor) -> str | None:
    if not valor:
        return None
    v = norm(str(valor))
    for s in sorted(sedes(), key=len, reverse=True):
        if norm(s) == v or norm(s) in v:
            return s
    return None


def monto(texto: str) -> float | None:
    """'S/ 5,680.00' -> 5680 · '5 mil' -> 5000 · '20k' -> 20000"""
    if texto is None:
        return None
    t = norm(str(texto)).replace("s/", "").replace("s/.", "")
    m = re.search(r"(\d+(?:[.,]\d+)*)\s*(mil|k)\b", t)
    if m:
        return float(m.group(1).replace(",", ".")) * 1000
    m = re.search(r"\d[\d,\.]*", t)
    if not m:
        return None
    s = m.group(0).rstrip(".,")
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return monto(str(v))


def buscar_modelo(texto: str) -> str | None:
    tokens = re.findall(r"[a-z0-9]+", norm(texto).replace("-", ""))
    candidatos = tokens + [a + b for a, b in zip(tokens, tokens[1:])]  # "mazda 3" -> "mazda3", "cx 30" -> "cx30"
    for c in candidatos:
        if c in _MODELOS_NORM:
            return _MODELOS_NORM[c]
    for w in tokens:  # errores de ortografía: "tucsón", "yariz", "corola"
        if len(w) >= 4 and not w.isdigit():
            m = difflib.get_close_matches(w, list(_MODELOS_NORM), n=1, cutoff=0.8)
            if m:
                return _MODELOS_NORM[m[0]]
    return None


def buscar_sede(texto: str) -> str | None:
    t = norm(texto)
    for s in sorted(sedes(), key=len, reverse=True):  # «Lima Norte» antes que «Lima»
        if norm(s) in t:
            return s
    por_nombre = {norm(s): s for s in sedes()}
    for w in re.findall(r"[a-z]{4,}", t):  # "chilcayo", "truijllo"
        m = difflib.get_close_matches(w, list(por_nombre), n=1, cutoff=0.8)
        if m:
            return por_nombre[m[0]]
    return None


def nombre_propio(texto: str) -> str | None:
    m = re.search(r"(?:soy|me llamo|mi nombre es|nombre:?)\s+([A-Za-zÁÉÍÓÚÑáéíóúñ]+(?:\s+[A-Za-zÁÉÍÓÚÑáéíóúñ]+){0,3})",
                  texto, re.I)
    if not m:
        return None
    partes = []
    for w in m.group(1).split():
        if norm(w) in _STOP:
            break
        partes.append(w.capitalize())
    return " ".join(partes) or None


# ---------------- consulta de reserva ----------------
def reglas_consulta(texto: str) -> dict:
    t = norm(texto)
    desc = None
    m = re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*(?:%|(?:por|x) ?\w{0,2}ciento|porciento)", t)
    if m:
        desc = float(m.group(1).replace(",", "."))
    elif re.search(r"sin descuento", t):
        desc = 0.0
    canal = None
    if re.search(r"whats|wsp|wasap|wasa", t):
        canal = "whatsapp"
    elif re.search(r"llam|telefono", t):
        canal = "llamada"
    elif re.search(r"visit|en (?:la )?tienda|estoy en la sede|vine|presen\w*al|local", t):
        canal = "visita"
    cond = condicion_de(texto)
    return {"modelo": buscar_modelo(texto), "sede": buscar_sede(texto),
            "descuento_pct": desc, "canal": canal, "condicion": cond, "color": color_de(texto),
            "cantidad": cantidad_de(texto), "descuento_monto": descuento_monto_de(texto)}


COLORES = ["rojo", "blanco", "gris", "azul", "negro", "plata", "plateado", "verde", "beige", "marron", "naranja",
           "amarillo", "dorado", "guinda"]
_NUMEROS = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10}


def color_de(texto: str) -> str | None:
    t = norm(texto)
    c = next((c for c in COLORES if re.search(rf"\b{c}[oa]?s?\b", t) or re.search(rf"\b{c[:-1]}[ao]s?\b", t)), None)
    return "plata" if c == "plateado" else c


def cantidad_de(texto: str) -> int | None:
    """Unidades pedidas (A9): «dos Yaris», «3 camionetas», «una flota». None = una."""
    t = norm(texto)
    if re.search(r"\bflota\b", t):
        return 10
    m = re.search(r"\b(dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d{1,3})\s+(unidades|autos|carros|vehiculos|"
                  r"camionetas|pickups|suvs|[a-z\-]+s?)\b", t)
    if not m:
        return None
    n = _NUMEROS.get(m.group(1)) or (int(m.group(1)) if m.group(1).isdigit() else 0)
    es_vehiculo = m.group(2) in {"unidades", "autos", "carros", "vehiculos", "camionetas", "pickups", "suvs"} or \
        buscar_modelo(m.group(2)) is not None
    return n if n > 1 and es_vehiculo else None


def descuento_monto_de(texto: str) -> dict | None:
    """«1000 dólares de descuento» / «descuento de 2 mil soles» -> {monto, moneda} (A8)."""
    t = norm(texto)
    m = (re.search(r"(\d[\d,\.]*\s*(?:mil|k)?)\s*(dolares|usd|us\$|soles|s/)\s*(?:de )?(?:descuento|rebaja)", t)
         or re.search(r"(?:descuento|rebaja) de (\d[\d,\.]*\s*(?:mil|k)?)\s*(dolares|usd|us\$|soles|s/)", t))
    if not m:
        return None
    return {"monto": monto(m.group(1)), "moneda": "PEN" if m.group(2) in {"soles", "s/"} else "USD"}


def condicion_de(texto: str) -> str | None:
    """«nuevo» o «seminuevo» si el cliente lo dijo (reglas)."""
    t = norm(texto)
    return "seminuevo" if re.search(r"seminuev|usad", t) else ("nuevo" if re.search(r"\b(0 ?km|nuevo|nueva)\b", t) else None)


CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def extraer_correo(texto: str) -> str | None:
    """Correo del cliente (por reglas: no es parte del formato entrenado del modelo, así no se reentrena)."""
    m = CORREO.search(texto or "")
    return m.group(0).strip(".").lower() if m else None


def extraer_consulta(texto: str) -> dict:
    r = reglas_consulta(texto)
    llm = _propuesta(prompts.EXTRAER_CONSULTA, texto, ConsultaReserva)
    out = {
        "modelo": modelo_valido(llm.get("modelo")) or r["modelo"],
        "sede": sede_valida(llm.get("sede")) or r["sede"],
        "descuento_pct": r["descuento_pct"] if r["descuento_pct"] is not None else _num(llm.get("descuento_pct")),
        "canal": llm.get("canal") if llm.get("canal") in {"whatsapp", "llamada", "visita"} else r["canal"],
        "condicion": llm.get("condicion") if llm.get("condicion") in {"nuevo", "seminuevo"} else r["condicion"],
        "correo": extraer_correo(texto),
        # por reglas (no son parte del formato entrenado): color preferido, varias unidades y descuento en monto
        "color": r["color"], "cantidad": r["cantidad"], "descuento_monto": r["descuento_monto"],
    }
    return out


# ---------------- solicitud de crédito ----------------
def reglas_solicitud(texto: str) -> dict:
    t = norm(texto)
    # C1: carné de extranjería (9 dígitos) solo si se menciona; un número suelto de 9 dígitos suele ser un celular
    dni = re.search(r"\b(?:carne|ce|carnet)\b.{0,30}?\b(\d{9})\b", t) or re.search(r"\b(\d{8})\b", t)
    ingreso = re.search(r"(?:gano|ingreso[s]?(?: mensual(?:es)?)?|sueldo|percibo)\D{0,20}(\d[\d,\.]*\s*(?:mil|k)?)", t)
    inicial = re.search(r"(\d[\d,\.]*\s*(?:mil|k)?)\s*(?:soles\s*)?(?:de )?(?:cuota )?inicial", t) or \
        re.search(r"inicial\D{0,25}?(\d[\d,\.]*\s*(?:mil|k)?)(?!\s*(?:meses|anos))", t)
    plazo = None
    m = re.search(r"(\d{2})\s*meses", t)
    if m:
        plazo = int(m.group(1))
    else:
        m = re.search(r"(\d)\s*anos", t)
        if m:
            plazo = int(m.group(1)) * 12
    return {"nombre": nombre_propio(texto), "dni": dni.group(1) if dni else None,
            "ingreso_mensual": monto(ingreso.group(1)) if ingreso else None,
            "modelo": buscar_modelo(texto), "cuota_inicial": monto(inicial.group(1)) if inicial else None,
            "plazo_meses": plazo, "documentos": documentos.mencionados(texto)}


def extraer_solicitud(texto: str) -> dict:
    r = reglas_solicitud(texto)
    llm = _propuesta(prompts.EXTRAER_SOLICITUD, texto, SolicitudCredito)
    dni = str(llm.get("dni") or "")
    plazo = llm.get("plazo_meses")
    docs = [d for d in (llm.get("documentos") or []) if isinstance(d, str) and d in texto]
    return {
        "nombre": r["nombre"] or (llm.get("nombre") if isinstance(llm.get("nombre"), str) else None),
        "dni": r["dni"] or (dni if re.fullmatch(r"\d{8}", dni) else None),
        "ingreso_mensual": r["ingreso_mensual"] or _num(llm.get("ingreso_mensual")),
        "modelo": modelo_valido(llm.get("modelo")) or r["modelo"],
        "cuota_inicial": r["cuota_inicial"] if r["cuota_inicial"] is not None else _num(llm.get("cuota_inicial")),
        "plazo_meses": int(plazo) if isinstance(plazo, (int, float)) and plazo else r["plazo_meses"],
        "documentos": list(dict.fromkeys(r["documentos"] + docs)),
        "correo": extraer_correo(texto),
        "sede": buscar_sede(texto),          # CRE-01 (por reglas: no cambia el formato entrenado del modelo)
        "entidad_preferida": entidad_mencionada(texto),  # A6
        "condicion": condicion_de(texto),
    }


# ---------------- documentos (OCR + LLM) ----------------
def reglas_documento(texto: str) -> dict:
    tipo = documentos.tipo_documento(texto)

    def g(p):
        m = re.search(p, texto, re.I)
        return m.group(1).strip() if m else None

    dni = g(r"(?:DNI|CE|Carn[eé] de extranjer[ií]a|N[°ºo]\.? de documento)[:\s]*(\d{8,9})")
    if tipo == "dni":
        return {"tipo": "dni", "dni": dni, "nombres": g(r"Nombres:\s*(.+)"), "apellidos": g(r"Apellidos:\s*(.+)")}
    if tipo == "boleta":
        return {"tipo": "boleta", "dni": dni, "empleador": g(r"(?:Empleador|Empresa):\s*(.+)"),
                "ingreso_bruto": monto(g(r"(?:Ingreso bruto|Remuneraci[oó]n bruta)[:\s]*(S/\s*[\d,\.]+)")),
                "ingreso_neto": ingreso_neto_de(texto),
                "fecha_ingreso": g(r"(?:Fecha de ingreso|Ingreso a la empresa)[:\s]*(\d{2}/\d{2}/\d{4})")}
    return {"tipo": "desconocido"}


def ingreso_neto_de(texto: str) -> float | None:
    """Ingreso neto MENSUAL del sustento: boleta (neto a pagar), recibo por honorarios (total neto) o declaración anual
    de renta (renta neta anual / 12). C2: los independientes sustentan con recibos o con su declaración."""
    def g(p):
        m = re.search(p, texto, re.I)
        return monto(m.group(1)) if m else None
    anual = g(r"(?:Renta neta anual|Ingresos? anual(?:es)?|Total de ingresos del a[nñ]o)[:\s]*(S/\s*[\d,\.]+)")
    if anual:
        return round(anual / 12, 2)
    return (g(r"Neto(?: a pagar| recibido)?[:\s]*(S/\s*[\d,\.]+)") or
            g(r"Total neto(?: recibido)?[:\s]*(S/\s*[\d,\.]+)") or g(r"Promedio mensual[:\s]*(S/\s*[\d,\.]+)"))


def entidad_mencionada(texto: str) -> str | None:
    """Entidad financiera que el cliente pidió por nombre (A6), si es una con convenio."""
    from autoland.tools import crm

    t = norm(texto)
    return next((e["entidad"] for e in crm.entidades() if norm(e["entidad"]) in t), None)


def extraer_documento(texto: str) -> dict:
    r = reglas_documento(texto)
    llm = _propuesta(prompts.EXTRAER_DOCUMENTO, texto, DocumentoExtraido)
    if llm.get("tipo") == r.get("tipo"):
        for k, v in llm.items():  # el LLM completa campos que las reglas no encontraron
            if r.get(k) in (None, "") and v not in (None, ""):
                r[k] = _num(v) if k.startswith("ingreso") else v
    return r


def a_json(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False)
