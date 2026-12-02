"""HERRAMIENTAS: cuatro "servidores MCP" con contrato, descripción y permiso explícitos.

Cada módulo (crm, mensajeria, documentos, entidades) es una API Python que usan los agentes.
mcp_servers/serve.py expone las mismas funciones como servidores MCP reales (FastMCP), y
autoland.tools.registry las expone como herramientas de LangChain (@tool) con contrato pydantic.
"""
