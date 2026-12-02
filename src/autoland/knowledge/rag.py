"""Cadena RAG en LCEL (S09): recuperar -> generar.

    {"docs": retriever, "pregunta": RunnablePassthrough()}
        .assign(respuesta = {contexto, pregunta} | prompt | llm | StrOutputParser())

El recuperador es un Runnable más; la pregunta pasa tal cual con RunnablePassthrough y el
contexto se inyecta en el prompt "usa solo el contexto" (prompts.CONSULTA_GENERAL).
El mensaje humano conserva el formato de siempre: "Contexto:\\n...\\n\\nPregunta: ...".
"""
from __future__ import annotations

from langchain_core.documents import Document
from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda, RunnableParallel, RunnablePassthrough

from autoland import llm as _llm
from autoland.knowledge import get_retriever
from autoland.llm import prompts
from autoland.llm.cadenas import _respaldo


def formatear(docs: list[Document]) -> str:
    return "\n".join(d.page_content for d in docs)


def prompt_rag() -> ChatPromptTemplate:
    return ChatPromptTemplate.from_messages([SystemMessage(content=prompts.CONSULTA_GENERAL),
                                             ("human", "Contexto:\n{contexto}\n\nPregunta: {pregunta}")])


def cadena_rag() -> Runnable:
    """str (pregunta) -> {"docs": [...], "pregunta": str, "respuesta": str}. respuesta vacía si el LLM falla."""
    generar = (RunnableLambda(lambda x: {"contexto": formatear(x["docs"]), "pregunta": x["pregunta"]}, name="inyectar_contexto")
               | prompt_rag() | _llm.get_llm() | StrOutputParser() | RunnableLambda(str.strip, name="limpiar"))
    generar = generar.with_fallbacks([_respaldo("")], exception_key="error")
    return (RunnableParallel(docs=get_retriever(), pregunta=RunnablePassthrough())
            .assign(respuesta=generar)
            .with_config(run_name="cadena_rag"))
