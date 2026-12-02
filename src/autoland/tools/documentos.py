"""mcp-documentos: Drive y OCR de los documentos del cliente.

En local los documentos son archivos de texto en data/sample_docs (simulan la salida del OCR).
El cliente los "adjunta" nombrándolos en el chat (p. ej. "adjunto dni_ana.txt y boleta_ana.txt")
o pegando el texto del documento directamente en la caja de texto.
"""
from __future__ import annotations

import re

from autoland.config import ROOT

DOCS_DIR = ROOT / "data" / "sample_docs"
PATRON = re.compile(r"\b[\w\-]+\.(?:txt|pdf|jpg|png)\b", re.I)


def mencionados(texto: str) -> list[str]:
    return list(dict.fromkeys(m.group(0) for m in PATRON.finditer(texto or "")))


def leer(nombre: str) -> str:
    """OCR simulado: devuelve el texto del documento."""
    p = DOCS_DIR / nombre
    if not p.exists():
        raise FileNotFoundError(f"Documento {nombre} no encontrado en Drive")
    return p.read_text(encoding="utf-8")


def disponibles() -> list[str]:
    return sorted(p.name for p in DOCS_DIR.glob("*.txt"))


def tipo_documento(texto: str) -> str:
    t = texto.lower()
    if "boleta" in t or "remuneraci" in t or "ingreso bruto" in t or "neto" in t:
        return "boleta"
    if "dni" in t or "documento nacional" in t:
        return "dni"
    return "desconocido"


ESQUEMAS = {"dni": ["dni", "nombres", "apellidos"], "boleta": ["dni", "ingreso_neto"]}


def validar_esquema(campos: dict) -> list[str]:
    """Devuelve los campos obligatorios que faltan según el tipo."""
    req = ESQUEMAS.get(campos.get("tipo", ""), [])
    return [c for c in req if not campos.get(c)]
