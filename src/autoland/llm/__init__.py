"""CAPA COGNITIVA.

get_llm(): ChatModel intercambiable (S09 · Model I/O) — hf (local) | ollama | endpoint (AWS a futuro) | mock.
Las llamadas de los agentes son cadenas LCEL (ver cadenas.py): `prompt | llm | parser`.
"""
from __future__ import annotations

from functools import lru_cache

from langchain_core.language_models.chat_models import BaseChatModel

from autoland.config import env, env_bool, settings


@lru_cache(maxsize=1)
def get_llm() -> BaseChatModel:
    backend = settings.llm_backend
    if backend == "hf":
        from autoland.llm.local_llama import LocalLlamaChat

        return LocalLlamaChat.load(
            base_dir=settings.base_model_dir, adapter_dir=settings.adapter_dir,
            merged_dir=settings.merged_model_dir, load_in_4bit=env_bool("LLM_LOAD_IN_4BIT", True),
            max_new_tokens=int(env("LLM_MAX_NEW_TOKENS", "256")))
    if backend == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(model=env("OLLAMA_MODEL", "autoland-llama32"),
                          base_url=env("OLLAMA_BASE_URL", "http://127.0.0.1:11434"), temperature=0,
                          keep_alive=keep_alive(), num_ctx=num_ctx())
    if backend == "endpoint":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(base_url=env("LLM_ENDPOINT_URL"), model=env("LLM_ENDPOINT_MODEL"),
                          api_key=env("LLM_ENDPOINT_API_KEY", "not-needed"), temperature=0)
    from autoland.llm.mock import MockChat

    return MockChat()


def num_ctx() -> int:
    """Ventana de contexto de Ollama (OLLAMA_NUM_CTX). Por defecto 16 384: con los 4 096 de Ollama el Deep Agent (prompt
    base de deepagents + herramientas + sub-agentes) no cabe. Una sola cifra para todo, así Ollama no recarga el modelo."""
    return int(env("OLLAMA_NUM_CTX", "16384"))


def keep_alive() -> int | str:
    """Cuánto mantiene Ollama el modelo en memoria tras cada llamada (OLLAMA_KEEP_ALIVE). Por defecto -1 = siempre.

    Ollama lo descarga a los 5 minutos sin uso y el siguiente mensaje paga 20–30 s de carga en CPU. Acepta un entero
    en segundos (-1 = indefinido, 0 = descargar al terminar) o una duración de Ollama como "30m"."""
    valor = env("OLLAMA_KEEP_ALIVE", "-1").strip()
    return int(valor) if valor.lstrip("-").isdigit() else valor


def precargar() -> bool:
    """Carga el modelo de Ollama en memoria al arrancar la API (la primera respuesta no espera la carga).

    Una petición sin prompt a /api/generate solo carga el modelo y fija su keep_alive. False si no aplica o falla."""
    if settings.llm_backend != "ollama":
        return False
    import httpx

    try:
        httpx.post(f"{env('OLLAMA_BASE_URL', 'http://127.0.0.1:11434')}/api/generate",
                   json={"model": env("OLLAMA_MODEL", "autoland-llama32"), "keep_alive": keep_alive(),
                         "options": {"num_ctx": num_ctx()}},
                   timeout=300).raise_for_status()
        return True
    except Exception:
        return False


def supports_scoring() -> bool:
    return settings.llm_backend == "hf"


def soporta_salida_estructurada() -> bool:
    """with_structured_output nativo (decodificación guiada por JSON Schema)."""
    return settings.llm_backend in {"ollama", "endpoint"}


# API de los agentes (cadenas LCEL). Se importa al final: cadenas.py usa get_llm() de este módulo.
from autoland.llm.cadenas import ask, ask_con_ejemplos, ask_json, ask_lote, ask_stream, estructurado  # noqa: E402,F401
