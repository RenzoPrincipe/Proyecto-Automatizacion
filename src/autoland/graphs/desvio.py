"""Desvíos durante una espera de datos del cliente (AG-01 `datos_reserva`, AG-02 `datos_credito`).

Mientras un trámite espera un dato (p. ej. el modelo), todo mensaje del cliente vuelve al nodo que lo pidió. Si el
mensaje no aporta ningún dato nuevo, no es una respuesta: es otra pregunta («¿en qué ciudades tienen sedes?», «hola»)
o el cliente quiere dejar el trámite. Sin este desvío el agente repetía «solo necesito el modelo» sin salida.

- cancelar: el cliente lo pide explícitamente -> se cierra el trámite.
- pregunta: la responde el asistente de consultas generales (herramientas de solo lectura y guardián de hechos) y el
  trámite sigue en pausa; se recuerda qué dato falta. Nada se ejecuta ni se reserva por este camino.
"""
from __future__ import annotations

import re

from autoland.graphs.state import m
from autoland.textutil import norm

ASISTENTE = "Asistente"
_CANCELAR = re.compile(r"\b(cancela\w*|anula\w*|olvida\w*|dejalo|ya no (quiero|deseo|me interesa)|no quiero (seguir|continuar|reservar|el credito))\b")


def aporto(nuevo: dict, previa: dict, claves: tuple[str, ...]) -> bool:
    """¿El mensaje trajo algún dato del trámite que no estaba antes?"""
    def vacio(v):
        return v in (None, "", [])
    return any(not vacio(nuevo.get(k)) and nuevo.get(k) != previa.get(k) and
               not (isinstance(nuevo.get(k), list) and set(nuevo[k]) <= set(previa.get(k) or []))
               for k in claves)


def clasificar(texto: str, con_datos: bool, completo: bool = False) -> str | None:
    """'cancelar', 'pregunta' o None (el mensaje es una respuesta normal a la espera).

    `completo`: el trámite ya tiene todos sus datos (p. ej. un asesor los corrigió con update_state) y el cliente solo
    pide seguir («listo»): no es una pregunta, se continúa."""
    if _CANCELAR.search(norm(texto or "")):
        return "cancelar"
    return None if con_datos or completo else "pregunta"


def responder_pregunta(texto: str, thread_id: str, agente: str, tramite: str, faltantes: str) -> list[dict]:
    """Respuesta del asistente general + recordatorio de lo que falta para seguir con el trámite."""
    from autoland.agents import consultor

    r = consultor.responder(texto, thread_id)
    msgs = [m(ASISTENTE, r["texto"])] if r and r.get("texto") else []
    pendiente = f": {faltantes}" if faltantes else ""
    msgs.append(m(agente, f"Tu {tramite} sigue en pausa. Cuando quieras continuar, indícame{pendiente}. "
                          "Si prefieres dejarla, escribe «cancelar»."))
    return msgs
