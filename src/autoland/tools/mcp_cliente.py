"""Cliente MCP (S09 · "MCP como USB-C"): carga como herramientas de LangChain las que publica el
servidor mcp_servers/serve.py, usando langchain-mcp-adapters.

Opcional: se activa con MCP_TOOLS=1. Sin la variable, el agente de consultas usa las mismas
herramientas en local (tools.registry), así las pruebas no dependen de levantar procesos.
"""
from __future__ import annotations

import asyncio
import os
import sys
from functools import lru_cache

from autoland.config import ROOT, env_bool

SERVIDOR = ROOT / "mcp_servers" / "serve.py"


def habilitado() -> bool:
    return env_bool("MCP_TOOLS")


def conexiones(servidor: str = "consultas") -> dict:
    # el servidor hereda el entorno (.env, RUNTIME_DIR, RAG_BACKEND...) para leer el mismo CRM y conocimiento
    return {servidor: {"command": sys.executable, "args": [str(SERVIDOR), servidor], "transport": "stdio",
                       "env": dict(os.environ)}}


@lru_cache(maxsize=4)
def _cargar(servidor: str) -> tuple:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    return tuple(asyncio.run(MultiServerMCPClient(conexiones(servidor)).get_tools()))


def herramientas_lectura() -> list:
    """Herramientas de solo lectura del servidor mcp-consultas (mismos nombres que tools.registry)."""
    return list(_cargar("consultas"))


def invocar(herramienta, args: dict):
    """Ejecuta una herramienta local (sync) o MCP (solo async) y devuelve su salida."""
    if getattr(herramienta, "func", None) is not None:
        return herramienta.invoke(args)
    return asyncio.run(herramienta.ainvoke(args))
