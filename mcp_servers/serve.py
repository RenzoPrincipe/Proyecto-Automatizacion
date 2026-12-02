"""Servidores MCP reales (FastMCP) con las mismas funciones que usan los agentes.

Uso:
    python mcp_servers/serve.py crm          # stdio
    python mcp_servers/serve.py entidades
    python mcp_servers/serve.py consultas    # solo lectura; lo consume el agente de consultas (MCP_TOOLS=1)
Para conectarlos a Claude Code o a langchain-mcp-adapters, ver README (sección MCP).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from autoland.tools import crm, documentos, entidades  # noqa: E402


def build(nombre: str) -> FastMCP:
    if nombre == "crm":
        s = FastMCP("mcp-crm")
        s.tool(description="Vehículos disponibles de un modelo en una sede")(crm.disponibilidad)
        s.tool(description="Precio vigente de lista")(crm.precio)
        s.tool(description="Inventario disponible (opcionalmente por segmento)")(crm.inventario_disponible)
        s.tool(description="Buscar expediente por clave de idempotencia")(crm.buscar_expediente)
        s.tool(description="Resumen de consultas, expedientes e inventario")(crm.resumen)
        return s
    if nombre == "documentos":
        s = FastMCP("mcp-documentos")
        s.tool(description="Texto OCR de un documento del cliente")(documentos.leer)
        s.tool(description="Documentos disponibles en Drive")(documentos.disponibles)
        return s
    if nombre == "entidades":
        s = FastMCP("mcp-entidades")
        s.tool(description="Criterios de las entidades financieras")(crm.entidades)
        s.tool(description="Enviar expediente a una entidad")(entidades.enviar_expediente)
        s.tool(description="Consultar la respuesta de la entidad")(entidades.consultar_respuesta)
        return s
    if nombre == "consultas":
        # Solo lectura, con los mismos nombres y contratos que tools.registry.HERRAMIENTAS_LECTURA:
        # es el servidor que consume el agente de consultas con MCP_TOOLS=1 (langchain-mcp-adapters).
        from autoland.tools.registry import HERRAMIENTAS_LECTURA

        s = FastMCP("mcp-consultas")
        for t in HERRAMIENTAS_LECTURA:
            s.tool(name=t.name, description=t.description)(t.func)
        return s
    raise SystemExit("Servidores: crm | documentos | entidades | consultas")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "crm").run()
