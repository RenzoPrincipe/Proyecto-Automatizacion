"""Pruebas sin GPU ni modelo: LLM_BACKEND=mock, RAG por palabras clave y runtime temporal."""
import os
import tempfile
import uuid

import pytest

os.environ.update(LLM_BACKEND="mock", RAG_BACKEND="keyword", RETRY_WAIT_SECONDS="0", LANGSMITH_TRACING="false",
                  LANGCHAIN_TRACING_V2="false",
                  RUNTIME_DIR=tempfile.mkdtemp(prefix="autoland-test-"))


@pytest.fixture(autouse=True)
def crm_limpio():
    from autoland.tools import crm

    crm.reset()
    yield


@pytest.fixture
def chat():
    """Devuelve una función say(texto) sobre una conversación nueva."""
    from autoland.chat import responder

    tid = "t-" + uuid.uuid4().hex[:8]
    return lambda texto: responder(tid, texto)


def textos(r):
    return " ".join(m["texto"] for m in r["mensajes"])
