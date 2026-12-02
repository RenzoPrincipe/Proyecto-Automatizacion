"""Compuerta de datos personales (Ley 29733): enmascara antes de indexar o trazar."""
import re

PATRONES = [
    (re.compile(r"\b\d{8}\b"), "[DNI]"),
    (re.compile(r"\b9\d{8}\b"), "[CELULAR]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    (re.compile(r"\b\d{11}\b"), "[RUC]"),
]


def enmascarar(texto: str) -> str:
    for pat, rep in PATRONES:
        texto = pat.sub(rep, texto)
    return texto


def tiene_pii(texto: str) -> bool:
    return any(p.search(texto) for p, _ in PATRONES)
