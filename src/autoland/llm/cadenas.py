"""CAPA LCEL (LangChain Expression Language) — S09.

Toda llamada al LLM es una cadena declarativa compuesta con el operador `|`:

    cadena_texto        = plantilla | llm | StrOutputParser()                      (+ with_fallbacks)
    cadena_json         = plantilla | llm | StrOutputParser() | extraer_json         (+ with_fallbacks)
    cadena_estructurada = plantilla | llm.with_structured_output(Esquema)  -> respaldo: texto | json | Esquema

Como cada cadena es un Runnable, hereda invoke / batch / stream / ainvoke sin código extra.

Reglas del proyecto que se mantienen:
- Mismo formato en entrenamiento e inferencia: la plantilla es exactamente [system, human] con los
  textos de prompts.py y la entrada del usuario sin cambios (lo mismo que generate_data.py).
- El flujo nunca depende del LLM: cualquier error cae al respaldo (`with_fallbacks`) que devuelve
  vacío y el agente usa sus reglas/plantillas.
"""
from __future__ import annotations

import json
import logging
import re
from typing import TypeVar

from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel

from autoland import llm as _llm

log = logging.getLogger(__name__)
E = TypeVar("E", bound=BaseModel)


# ---------------- piezas ----------------
def plantilla(system: str) -> ChatPromptTemplate:
    """ChatPromptTemplate [system, human]. El system va como mensaje literal (sus llaves no son variables)."""
    return ChatPromptTemplate.from_messages([SystemMessage(content=system), ("human", "{entrada}")])


def extraer_json(texto: str) -> dict:
    """Parser tolerante: toma el primer objeto JSON del texto (el modelo a veces agrega texto alrededor)."""
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _respaldo(valor):
    """Runnable de respaldo: registra el error y devuelve un valor neutro."""
    def _f(entrada):
        err = entrada.get("error") if isinstance(entrada, dict) else None
        log.warning("LLM no disponible (%s); se usa el respaldo determinista", err)
        return valor
    return RunnableLambda(_f, name="respaldo_determinista")


def _validar(esquema: type[E]):
    return RunnableLambda(lambda d: esquema.model_validate(d) if d else None, name=f"validar_{esquema.__name__}")


# ---------------- cadenas ----------------
def cadena_texto(system: str) -> Runnable:
    """prompt | llm | StrOutputParser  ->  str  (vacío si el LLM falla)."""
    principal = plantilla(system) | _llm.get_llm() | StrOutputParser() | RunnableLambda(str.strip, name="limpiar")
    return principal.with_fallbacks([_respaldo("")], exception_key="error").with_config(run_name="cadena_texto")


def cadena_json(system: str) -> Runnable:
    """prompt | llm | StrOutputParser | extraer_json  ->  dict  (vacío si el LLM falla)."""
    principal = plantilla(system) | _llm.get_llm() | StrOutputParser() | RunnableLambda(extraer_json, name="extraer_json")
    return principal.with_fallbacks([_respaldo({})], exception_key="error").with_config(run_name="cadena_json")


def cadena_estructurada(system: str, esquema: type[E]) -> Runnable:
    """prompt | llm.with_structured_output(Esquema)  ->  instancia de Esquema o None.

    Con backends que soportan salida estructurada nativa (Ollama, endpoint OpenAI-compatible) se usa
    `with_structured_output` (decodificación guiada por el JSON Schema). Si no la soportan o falla, el
    respaldo es la cadena de texto + parser JSON + validación Pydantic, y al final None.
    """
    por_texto = plantilla(system) | _llm.get_llm() | StrOutputParser() | RunnableLambda(extraer_json) | _validar(esquema)
    respaldos = [por_texto, _respaldo(None)]
    if _llm.soporta_salida_estructurada():
        try:
            nativa = plantilla(system) | _llm.get_llm().with_structured_output(esquema, method="json_schema")
            return nativa.with_fallbacks(respaldos, exception_key="error").with_config(run_name=f"estructurada_{esquema.__name__}")
        except (NotImplementedError, TypeError, ValueError) as e:
            log.info("with_structured_output no disponible (%s); se usa el parser", e)
    return por_texto.with_fallbacks(respaldos[1:], exception_key="error").with_config(
        run_name=f"estructurada_{esquema.__name__}")


def cadena_con_ejemplos(system: str, ejemplos: list[tuple[str, str]]) -> Runnable:
    """[system, (human, ai)×n, human] | llm | StrOutputParser  ->  str (vacío si el LLM falla). Pocos ejemplos
    (few-shot) para clasificaciones cortas que no son tareas entrenadas (p. ej. el juez de propósitos)."""
    mensajes = [SystemMessage(content=system)]
    for pregunta, respuesta in ejemplos:
        mensajes += [("human", pregunta.replace("{", "{{").replace("}", "}}")),
                     ("ai", respuesta.replace("{", "{{").replace("}", "}}"))]
    principal = (ChatPromptTemplate.from_messages([*mensajes, ("human", "{entrada}")]) | _llm.get_llm()
                 | StrOutputParser() | RunnableLambda(str.strip, name="limpiar"))
    return principal.with_fallbacks([_respaldo("")], exception_key="error").with_config(run_name="cadena_con_ejemplos")


# ---------------- API de los agentes ----------------
def ask(system: str, user: str) -> str:
    """Llamada simple al LLM con LCEL; nunca lanza excepción (los agentes tienen respaldo)."""
    return cadena_texto(system).invoke({"entrada": user})


def ask_con_ejemplos(system: str, ejemplos: list[tuple[str, str]], user: str) -> str:
    """Como `ask`, con ejemplos de pregunta→respuesta antes del mensaje (few-shot)."""
    return cadena_con_ejemplos(system, ejemplos).invoke({"entrada": user})


def ask_json(system: str, user: str) -> dict:
    """Pide JSON al modelo con LCEL y lo parsea de forma tolerante."""
    return cadena_json(system).invoke({"entrada": user})


def estructurado(system: str, user: str, esquema: type[E]) -> E | None:
    """Salida estructurada tipada (Pydantic). None si el LLM no propone nada válido."""
    out = cadena_estructurada(system, esquema).invoke({"entrada": user})
    return out if isinstance(out, esquema) else None


def ask_lote(system: str, users: list[str], max_concurrency: int = 4) -> list[str]:
    """Varias entradas con el mismo prompt en paralelo (`Runnable.batch`)."""
    return cadena_texto(system).batch([{"entrada": u} for u in users], config={"max_concurrency": max_concurrency})


def ask_stream(system: str, user: str):
    """Streaming token a token (`Runnable.stream`)."""
    yield from cadena_texto(system).stream({"entrada": user})
