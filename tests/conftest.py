"""Pruebas sin GPU ni modelo (y sin red: servicio de entidades dentro del proceso, sin SMTP ni planificador;
los documentos de ejemplo de data/sample_docs se aceptan): LLM_BACKEND=mock, RAG por palabras clave, decisión por reglas y runtime temporal.

Herméticas: no dependen de lo que haya en models/ ni en .env (DECISION_BACKEND=reglas aunque existan las cabezas
entrenadas; MODERACION_BACKEND=reglas aunque Ollama tenga Llama Guard; AUTOLAND_ENTORNO=desarrollo aunque el .env diga produccion).
"""
import os
import tempfile
import uuid

import pytest

os.environ.update(LLM_BACKEND="mock", RAG_BACKEND="keyword", DECISION_BACKEND="reglas", MODERACION_BACKEND="reglas",
                  ENTIDADES_URL="inproc", CORREO_OBLIGATORIO="0", DOCUMENTOS_EJEMPLO="1", PLANIFICADOR="0", SMTP_HOST="", PERMITIR_COMANDOS_PRUEBA="1",
                  AUTOLAND_ENTORNO="desarrollo",
                  RETRY_WAIT_SECONDS="0", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false",
                  RUNTIME_DIR=tempfile.mkdtemp(prefix="autoland-test-"))


@pytest.fixture(autouse=True)
def crm_limpio():
    from autoland.tools import crm

    from autoland import planificador

    crm.reset()
    planificador._db().execute("DELETE FROM plazos")  # cada prueba empieza sin plazos de otras conversaciones
    yield


@pytest.fixture
def chat():
    """Devuelve una función say(texto) sobre una conversación nueva."""
    from autoland.chat import responder

    tid = "t-" + uuid.uuid4().hex[:8]
    return lambda texto: responder(tid, texto)


def textos(r):
    return " ".join(m["texto"] for m in r["mensajes"])
