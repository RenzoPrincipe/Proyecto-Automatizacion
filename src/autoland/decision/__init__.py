"""CAPA DE DECISIÓN (Sistema 1): decide() tipada y calibrada.

Cada decisión devuelve la opción, su probabilidad p, la distribución completa y la ruta
de la compuerta HITL por riesgo:
    p >= tau_auto            -> "auto"      (el agente ejecuta)
    tau_rev <= p < tau_auto  -> "revision"  (revisión humana)
    p < tau_rev              -> "escala"
Backends intercambiables: cabeza calibrada local (sklearn) <-> Llama 3.2 3B (puntuación de opciones) <-> reglas.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from autoland.config import policy, settings
from autoland.decision import heads, rules


@dataclass
class Decision:
    tipo: str
    opcion: Any
    p: float
    distribucion: dict[str, float] = field(default_factory=dict)
    backend: str = "reglas"
    ruta: str = "auto"
    evidencia: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["p"] = round(self.p, 4)
        d["distribucion"] = {k: round(v, 4) for k, v in self.distribucion.items()}
        return d


def ruta(tipo: str, p: float) -> str:
    u = policy()["umbrales"].get(tipo, {"tau_auto": 0.7, "tau_rev": 0.5})
    if p >= u["tau_auto"]:
        return "auto"
    if p >= u["tau_rev"]:
        return "revision"
    return "escala"


def _build(tipo: str, dist: dict[str, float], backend: str, evidencia: dict | None = None) -> Decision:
    opcion = max(dist, key=dist.get)
    p = dist[opcion]
    return Decision(tipo, opcion, p, dist, backend, ruta(tipo, p), evidencia or {})


# Tipos de texto -> opciones y prompt para la puntuación con el LLM
_TEXT_TYPES = {
    "intencion": (["reserva", "credito", "otro", "consulta"],
                  "Clasifica la intención del mensaje del cliente de Autoland: reserva, credito, consulta (pregunta "
                  "informativa: precios, catálogo, sedes, requisitos) u otro. Responde la etiqueta."),
    "confirmacion": (["si", "no"],
                     "El cliente recibió una propuesta de reserva. ¿Su respuesta la confirma? Responde si o no."),
    "aprobacion_humana": (["aprueba", "rechaza"],
                          "Un responsable de Autoland responde a una solicitud de autorización. ¿Aprueba o rechaza?"),
}


def decide_texto(tipo: str, texto: str) -> Decision:
    """Decisión tipada 'Opción' sobre un texto libre."""
    opciones, instruccion = _TEXT_TYPES[tipo]
    backend = settings.decision_backend

    if backend in {"auto", "head"}:
        dist = heads.predict(tipo, texto)
        if dist:
            return _build(tipo, dist, "cabeza_calibrada", {"texto": texto})

    if backend in {"auto", "llm"}:
        from autoland.llm import get_llm, supports_scoring

        if supports_scoring():
            try:
                dist = get_llm().score_options(instruccion, texto, opciones)
                return _build(tipo, dist, "llama32_scoring", {"texto": texto})
            except Exception:
                pass

    return _build(tipo, rules.classify(tipo, texto), "reglas", {"texto": texto})


def decide_puntajes(tipo: str, puntajes: dict[str, float], temperatura: float = 1.0,
                    evidencia: dict | None = None) -> Decision:
    """Decisión tipada 'Puntaje': softmax de puntajes deterministas -> p calibrable."""
    if not puntajes:
        return Decision(tipo, None, 0.0, {}, "reglas", "escala", evidencia or {})
    m = max(puntajes.values())
    exp = {k: math.exp((v - m) / temperatura) for k, v in puntajes.items()}
    z = sum(exp.values())
    return _build(tipo, {k: v / z for k, v in exp.items()}, "puntaje", evidencia)


def decide_booleano(tipo: str, valor: bool, p: float | None = None, evidencia: dict | None = None) -> Decision:
    """Decisión tipada 'Booleano' (p. ej. contrato válido, evidencia suficiente)."""
    p = (1.0 if valor else 0.0) if p is None else p
    dist = {"true": p, "false": 1 - p}
    d = Decision(tipo, valor, max(p, 1 - p), dist, "reglas", "auto", evidencia or {})
    d.ruta = ruta(tipo, p)
    return d
