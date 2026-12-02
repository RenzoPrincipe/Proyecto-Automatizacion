"""Analista virtual (Deep Agent): planificación, subagentes, archivos virtuales, solo lectura y guardián de hechos.

Se usa un "modelo de guion": un ChatModel falso que devuelve respuestas fijas en orden, para probar
el ciclo completo del agente sin GPU ni API externa y con resultados repetibles.
"""
from typing import Any

import pytest
from conftest import textos
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ValidationError

from autoland.agents import analista


class Guion(BaseChatModel):
    respuestas: list = []

    @property
    def _llm_type(self) -> str:
        return "guion"

    def bind_tools(self, tools, **kwargs: Any) -> "Guion":
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self.respuestas.pop(0))])


def llamada(nombre: str, args: dict, i: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nombre, "args": args, "id": i}])


@pytest.fixture
def una_reserva_confirmada(chat):
    chat("Hola, quiero reservar un Tucson en Trujillo con 3% de descuento")
    chat("sí, confirmo")


def guion(final: str) -> Guion:
    return Guion(respuestas=[
        llamada("write_todos", {"todos": [{"content": "Contar reservas por estado", "status": "in_progress"},
                                          {"content": "Redactar informe", "status": "pending"}]}, "t1"),
        llamada("task", {"description": "Cuenta las consultas de reserva por estado", "subagent_type": "datos-crm"}, "t2"),
        llamada("consultas_agrupadas", {"por": "estado"}, "s1"),          # dentro del subagente datos-crm
        AIMessage(content="Hay 1 consulta confirmada."),                    # fin del subagente
        llamada("write_file", {"file_path": "/informe.md", "content": final}, "t3"),
        AIMessage(content=final),
    ])


def test_ciclo_deep_agent_plan_subagente_y_archivos(una_reserva_confirmada):
    r = analista.investigar("¿cómo van las reservas?", modelo=guion("Hay 1 consulta de reserva confirmada."))
    assert r["plan"] == ["Contar reservas por estado", "Redactar informe"]      # write_todos
    assert r["herramientas"] == ["consultas_agrupadas"]                          # la usó el subagente
    assert r["archivos"] == ["/informe.md"]                                      # sistema de archivos virtual
    assert not r["respaldo"] and r["texto"] == "Hay 1 consulta de reserva confirmada."


def test_guardian_descarta_cifras_inventadas(una_reserva_confirmada):
    r = analista.investigar("¿cómo van las reservas?", modelo=guion("Hay 57 reservas confirmadas este mes."))
    assert r["respaldo"] and "57" not in r["texto"]
    assert "Consultas de reserva por estado: confirmada 1" in r["texto"]


def test_sin_shell_ni_borrado():
    assert "execute" not in analista.ARCHIVOS_PERMITIDOS and "delete" not in analista.ARCHIVOS_PERMITIDOS
    g = Guion(respuestas=[llamada("execute", {"command": "dir"}, "e1"), AIMessage(content="listo")])
    out = analista.construir(g).invoke({"messages": [{"role": "user", "content": "lista archivos"}]})
    tool_msg = next(m for m in out["messages"] if m.type == "tool")
    assert tool_msg.status == "error" and "execute is not a valid tool" in tool_msg.content


def test_herramientas_con_lista_blanca_de_columnas():
    with pytest.raises(ValidationError):
        analista.consultas_agrupadas.invoke({"por": "sede; DROP TABLE consultas"})
    assert all("dni" not in str(f).lower() for f in analista.consultas_agrupadas.invoke({"por": "sede"}))


def test_solo_personal_y_no_interrumpe_el_proceso_en_espera(chat):
    r = chat("/investigar ¿cómo van las reservas?")
    assert "solo" in textos(r).lower() or "es para asesor" in textos(r)
    chat("quiero reservar un Corolla")                    # AG-01 queda esperando la sede
    chat("/rol jefe")
    r = chat("/investigar ¿cómo van las reservas confirmadas?")
    assert any(m["agente"] == analista.AGENTE for m in r["mensajes"])
    assert "Consultas de reserva por estado" in textos(r)   # mock: informe determinista
    assert r["espera"] and r["espera"]["roles"] == ["cliente"]  # la reserva sigue esperando
