"""Estados de los grafos (persistidos por el checkpointer en cada paso).

Aislamiento de contexto (patrón supervisor, S09): el supervisor solo conoce la conversación
(`Estado`); cada agente especialista (AG-01, AG-02) es un SUBGRAFO con su propio estado privado
(`EstadoReserva`, `EstadoCredito`). El subgrafo recibe `Entrada` y devuelve solo `Salida`
(mensajes nuevos y desenlace): AG-01 no ve el expediente de crédito ni AG-02 la reserva.
"""
from __future__ import annotations

from operator import add
from typing import Annotated, TypedDict

from langgraph.types import interrupt

# Etiquetas visibles en el chat
ORQ = "Orquestador · supervisor"
AG01 = "AG-01 · Orquestador de reservas"
AG02 = "AG-02 · Orquestador de expedientes"
A1, A2, A3, A4 = "A1 · Disponibilidad", "A2 · Precio", "A3 · Alternativa", "A4 · Conversacional"
A5, A6, A7, A8 = "A5 · Extracción", "A6 · Entidad", "A7 · Envío", "A8 · Conversacional"
HITL = "Compuerta HITL"
SIS = "Sistema"


class Estado(TypedDict, total=False):
    """Estado del supervisor: solo la conversación."""
    mensajes: Annotated[list[dict], add]     # salida al chat: {agente, texto, estilo?}
    entrada: str                             # último mensaje del usuario
    previo: str                              # texto ambiguo pendiente de clasificar
    rol: str                                 # cliente | asesor | jefe | analista
    canal: str                               # whatsapp | llamada | visita
    proceso: str                             # reserva | credito | reserva+credito | otro | investigacion
    modo: str                                # "" (chat) | "investigar" (analista virtual, personal)
    desenlace: str
    # Supervisor híbrido (multi-intención): plan secuencial y resultados de cada especialista
    actual: str                              # tarea en curso: reserva | credito
    plan: list[str]                          # tareas pendientes, en orden
    resultados: list[dict]                   # [{proceso, desenlace, resultado}] de las tareas terminadas
    resultado: dict                          # último resultado devuelto por un especialista
    contexto: dict                           # hechos que el supervisor comparte con el siguiente especialista


class Entrada(TypedDict, total=False):
    """Lo único que el supervisor entrega a un agente especialista."""
    entrada: str
    previo: str
    rol: str
    canal: str
    contexto: dict                           # p. ej. el vehículo que AG-01 acaba de reservar (para AG-02)


class Salida(TypedDict, total=False):
    """Lo único que un agente especialista devuelve al supervisor."""
    mensajes: Annotated[list[dict], add]
    desenlace: str
    resultado: dict                          # hechos clave para el supervisor (sin datos personales)


class EstadoAgente(Entrada, total=False):
    """Base del estado privado de cada subgrafo."""
    mensajes: Annotated[list[dict], add]
    run: str                                 # id de la ejecución (filtra resultados paralelos)
    espera: dict                             # qué se espera: {tipo, retorno, roles, accion, horas, ...}
    evento: dict                             # valor con el que se reanudó la espera
    desenlace: str
    resultado: dict


class EstadoReserva(EstadoAgente, total=False):
    """AG-01: contexto privado de la consulta de reserva."""
    consulta: dict
    reserva: dict
    precio_ref: dict
    disp: Annotated[list[dict], add]         # multi-instancia por sede (A1)


class EstadoCredito(EstadoAgente, total=False):
    """AG-02: contexto privado del expediente de crédito."""
    solicitud: dict
    expediente: dict
    docs: Annotated[list[dict], add]         # multi-instancia por documento (A5)


def m(agente: str, texto: str, estilo: str = "agente") -> dict:
    return {"agente": agente, "texto": texto, "estilo": estilo}


def nota(texto: str, agente: str = HITL) -> dict:
    """Mensaje interno (para el personal), se muestra atenuado en el chat."""
    return {"agente": agente, "texto": texto, "estilo": "sistema"}


def esperar(st: EstadoAgente) -> dict:
    """Nodo genérico de espera: pausa el grafo (LangGraph interrupt) hasta el siguiente mensaje
    del chat o un avance del reloj simulado (/avanzar). El router lo devuelve a st['espera']['retorno']."""
    ev = interrupt(st.get("espera", {}))
    return {"evento": ev}


def volver(st: EstadoAgente) -> str:
    """Arista condicional de `esperar`: regresa al nodo que pidió la espera."""
    return (st.get("espera") or {}).get("retorno", "__end__")


def thread(config) -> str:
    return config["configurable"]["thread_id"]
