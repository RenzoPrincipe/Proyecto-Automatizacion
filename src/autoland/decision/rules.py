"""Clasificador de reglas (respaldo cuando no hay cabeza entrenada ni LLM). Devuelve una distribución."""
from __future__ import annotations

import math
import re

from autoland.domain import nombres_modelos
from autoland.textutil import norm

KEYWORDS = {
    "intencion": {
        "reserva": ["reserv", "separ", "apart", "disponib", "stock", "tienen el", "tienen la", "precio",
                    "descuento", "cuanto cuesta", "cuanto esta", "comprar", "quiero el", "quiero un", "busco"],
        "credito": ["credito", "financ", "cuota", "prestamo", "banco", "inicial", "boleta", "plazo",
                    "meses", "evaluacion crediticia", "sueldo", "ingreso"],
        "otro": ["horario", "garantia", "direccion", "donde queda", "ubicacion", "prueba de manejo",
                 "atienden", "telefono", "hola", "gracias", "traslado", "medios de pago", "buenas", "buenos dias"],
        # preguntas informativas que no inician un trámite (van al asistente, no a AG-01/AG-02)
        "consulta": [r"que (autos|modelos|marcas|camionetas|vehiculos|carros|suv)", "requisito", "que documentos",
                     "tasa", "sedes", "cedes", "en que ciudad", "recomiend", "diferencia", "mas barato",
                     "que plazos", "con que bancos", "cuanto cuesta", "precio del", "que colores"],
    },
    "confirmacion": {
        "si": [r"\bsi\b", "confirm", "acepto", "dale", r"\bok\b", "de acuerdo", "reservalo", "adelante",
               "perfecto", "listo", "me interesa", "va ", "claro"],
        "no": [r"\bno\b", "cancel", "ya no", "rechaz", "no me interesa", "despues", "lo pienso", "muy caro", "paso"],
    },
    "aprobacion_humana": {
        "aprueba": ["aprueb", "autoriz", "aprobado", r"\bok\b", r"\bsi\b", "procede", "conforme", "valid"],
        "rechaza": ["rechaz", "no autoriz", "deneg", r"\bno\b", "no procede", "improcedente"],
    },
}


PIDE_TRAMITE = r"reserv|separ|apart|solicit|tramit|quiero|deseo|quisiera|necesito|me interesa|adjunt|\bdni\b|gano"


def classify(tipo: str, texto: str) -> dict[str, float]:
    t = norm(texto)
    scores = {}
    for label, kws in KEYWORDS[tipo].items():
        scores[label] = sum(1.0 for k in kws if re.search(k, t))
    if tipo == "intencion" and any(norm(m) in t for m in nombres_modelos()):
        scores["reserva"] += 0.8 if scores["credito"] == 0 else 0.0
    if tipo == "intencion" and scores["consulta"] and not re.search(PIDE_TRAMITE, t):
        # pregunta informativa sin pedir un trámite («¿qué documentos piden para un crédito?»): no abre AG-01/AG-02
        scores["consulta"] += scores["reserva"] + scores["credito"]
        scores["reserva"] = scores["credito"] = 0.0
    if tipo == "intencion" and not scores["consulta"]:
        scores.pop("consulta")  # sin señales de consulta no compite: no diluye la confianza de las otras intenciones
    if tipo in {"confirmacion", "aprobacion_humana"}:
        neg = "no" if tipo == "confirmacion" else "rechaza"
        if re.search(r"\bno\b", t):  # una negación pesa más que un "ok" suelto
            scores[neg] += 1.0
    # softmax con temperatura: sin señales -> distribución plana (baja confianza -> HITL/aclaración)
    exp = {k: math.exp(1.6 * v) for k, v in scores.items()}
    z = sum(exp.values())
    return {k: v / z for k, v in exp.items()}
