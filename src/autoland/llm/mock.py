"""Backend mock: sin modelo. Solo para pruebas y CI; los agentes caen a sus reglas y plantillas.

Soporta `bind_tools` para probar el ciclo de tool calling (S09) sin GPU: ante la pregunta del
usuario emite una intención de llamada (`tool_calls`) elegida por reglas simples; tras recibir
los ToolMessage devuelve texto vacío, de modo que el agente redacta con su respaldo determinista.
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.utils.function_calling import convert_to_openai_tool


class MockChat(BaseChatModel):
    herramientas: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "autoland-mock"

    def bind_tools(self, tools, **kwargs: Any) -> "MockChat":
        nombres = [convert_to_openai_tool(t)["function"]["name"] for t in tools]
        return self.model_copy(update={"herramientas": nombres})

    def _elegir(self, texto: str) -> AIMessage:
        from autoland.agents.extraccion import buscar_modelo, buscar_sede
        from autoland.textutil import norm

        t, modelo, sede = norm(texto), buscar_modelo(texto), buscar_sede(texto)
        segmento = next((s for s in ("suv", "sedan", "pickup", "hatchback") if s in t), None)
        llamada = None
        if modelo and re.search(r"precio|cuest|cuanto|vale", t) and "crm_precio" in self.herramientas:
            llamada = ("crm_precio", {"modelo": modelo, "condicion": "seminuevo" if "seminuev" in t else "nuevo"})
        elif modelo and sede and "crm_disponibilidad" in self.herramientas:
            llamada = ("crm_disponibilidad", {"modelo": modelo, "sede": sede})
        elif (segmento or re.search(r"que (autos|vehiculos|carros)|inventario", t)) and "crm_inventario" in self.herramientas:
            llamada = ("crm_inventario", {"segmento": segmento, "sede": sede})
        elif "politicas_buscar" in self.herramientas:
            llamada = ("politicas_buscar", {"consulta": texto})
        if llamada is None:
            return AIMessage(content="")
        return AIMessage(content="", tool_calls=[{"name": llamada[0], "args": llamada[1], "id": "call_" + uuid.uuid4().hex[:8]}])

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None,
                  run_manager: Any = None, **kwargs: Any) -> ChatResult:
        if self.herramientas and messages and isinstance(messages[-1], HumanMessage):
            return ChatResult(generations=[ChatGeneration(message=self._elegir(str(messages[-1].content)))])
        # Respuesta vacía: obliga a usar el respaldo determinista (regex/plantillas)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=""))])
