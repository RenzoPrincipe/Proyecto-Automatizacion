"""Herramientas de LangChain (@tool) con contrato Pydantic y permiso por rol (S09 · Tools).

La firma tipada y el docstring son la interfaz con el modelo: el LLM los lee para decidir
cuándo llamar cada herramienta (`llm.bind_tools(...)`).

- HERRAMIENTAS_LECTURA: solo lectura; las usa el agente de consultas con tool calling
  (agents/consultor.py). Un agente libre NUNCA recibe herramientas de escritura.
- TOOLS: todas, incluida la escritura (entidades_enviar), para inspección y para los
  servidores MCP. Los grafos del BPMN llaman a los módulos directamente para mantener el
  flujo determinista.
"""
from __future__ import annotations

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from autoland.tools import crm, documentos, entidades

# servidor MCP -> roles que pueden usar sus herramientas de escritura
PERMISOS_MCP = {
    "mcp-crm": {"lectura": ["agente", "asesor", "jefe", "analista"], "escritura": ["agente"]},
    "mcp-mensajeria": {"escritura": ["agente"]},
    "mcp-documentos": {"lectura": ["agente", "analista"]},
    "mcp-entidades": {"escritura": ["agente", "analista"]},
}


class DisponibilidadIn(BaseModel):
    modelo: str = Field(description="Modelo del catálogo, p. ej. 'Tucson'")
    sede: str = Field(description="Trujillo, Chiclayo, Piura o Lima")


@tool("crm_disponibilidad", args_schema=DisponibilidadIn)
def crm_disponibilidad(modelo: str, sede: str) -> list[dict]:
    """[mcp-crm · lectura] Vehículos disponibles de un modelo en una sede."""
    return crm.disponibilidad(modelo, sede)


class PrecioIn(BaseModel):
    modelo: str = Field(description="Modelo del catálogo, p. ej. 'Corolla'")
    condicion: str = Field("nuevo", pattern="^(nuevo|seminuevo)$", description="nuevo o seminuevo")


@tool("crm_precio", args_schema=PrecioIn)
def crm_precio(modelo: str, condicion: str = "nuevo") -> dict | None:
    """[mcp-crm · lectura] Precio vigente de lista (USD y S/)."""
    return crm.precio(modelo, condicion)


class InventarioIn(BaseModel):
    segmento: str | None = Field(None, description="suv, sedan, pickup o hatchback (opcional)")
    sede: str | None = Field(None, description="Trujillo, Chiclayo, Piura o Lima (opcional)")


@tool("crm_inventario", args_schema=InventarioIn)
def crm_inventario(segmento: str | None = None, sede: str | None = None) -> list[dict]:
    """[mcp-crm · lectura] Vehículos disponibles, opcionalmente filtrados por segmento y sede (máx. 10)."""
    filas = crm.inventario_disponible(segmento)
    if sede:
        filas = [v for v in filas if v["sede"].lower() == sede.lower()]
    return [{k: v[k] for k in ("modelo", "marca", "condicion", "anio", "sede", "segmento") if k in v} for v in filas[:10]]


class PoliticasIn(BaseModel):
    consulta: str = Field(description="Pregunta o tema a buscar en políticas, FAQ y catálogo")


@tool("politicas_buscar", args_schema=PoliticasIn)
def politicas_buscar(consulta: str) -> list[str]:
    """[RAG · lectura] Fragmentos de políticas comerciales, preguntas frecuentes y catálogo de Autoland."""
    from autoland.knowledge import buscar

    return [d.page_content for d in buscar(consulta)]


class DocIn(BaseModel):
    nombre: str = Field(description="Nombre del archivo en Drive, p. ej. dni_ana.txt")


@tool("documentos_leer", args_schema=DocIn)
def documentos_leer(nombre: str) -> str:
    """[mcp-documentos · lectura] Texto OCR de un documento del cliente."""
    return documentos.leer(nombre)


@tool("entidades_criterios")
def entidades_criterios() -> list[dict]:
    """[mcp-entidades · lectura] Criterios de evaluación de las entidades financieras."""
    return crm.entidades()


@tool("entidades_enviar")
def entidades_enviar(entidad: str, expediente: dict) -> str:
    """[mcp-entidades · escritura] Envía el expediente a la API de la entidad. Devuelve el acuse."""
    return entidades.enviar_expediente(entidad, expediente)


HERRAMIENTAS_LECTURA = [politicas_buscar, crm_precio, crm_disponibilidad, crm_inventario]
TOOLS = [crm_disponibilidad, crm_precio, crm_inventario, politicas_buscar, documentos_leer, entidades_criterios,
         entidades_enviar]
