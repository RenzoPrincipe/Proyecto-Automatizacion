"""Pruebas de los conceptos de la Sesión 09 (LangChain + LangGraph) aplicados a Autoland.

LCEL · salida estructurada · RAG · tool calling · subgrafos (aislamiento de contexto) ·
update_state / get_state_history · streaming · checkpointer · MCP · evaluación (LLM-as-judge).
"""
import asyncio
import importlib.util
import json
from typing import Any

import pytest
from conftest import textos
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable

from autoland import llm as llm_mod
from autoland.config import ROOT


class Guion(BaseChatModel):
    """Modelo falso que devuelve una lista de AIMessage en orden (admite bind_tools)."""
    respuestas: list = []

    @property
    def _llm_type(self) -> str:
        return "guion"

    def bind_tools(self, tools, **kwargs: Any) -> "Guion":
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self.respuestas.pop(0))])


class Roto(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "roto"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        raise ConnectionError("GPU caída")


def usar(monkeypatch, modelo):
    monkeypatch.setattr(llm_mod, "get_llm", lambda: modelo)


# ---------------- LCEL ----------------
def test_cadena_lcel_runnable_invoke_batch_stream(monkeypatch):
    from autoland.llm import cadenas, prompts

    usar(monkeypatch, FakeListChatModel(responses=["hola", "mundo", "streaming"]))
    cadena = cadenas.cadena_texto(prompts.MENSAJE)
    assert isinstance(cadena, Runnable)
    assert cadena.invoke({"entrada": "x"}) == "hola"
    assert cadenas.ask_lote(prompts.MENSAJE, ["a"]) == ["mundo"]
    assert "".join(cadenas.ask_stream(prompts.MENSAJE, "b")) == "streaming"


def test_plantilla_conserva_el_formato_de_entrenamiento():
    from autoland.llm import prompts
    from autoland.llm.cadenas import plantilla

    msgs = plantilla(prompts.EXTRAER_DOCUMENTO).invoke({"entrada": "DNI: 45781236"}).to_messages()
    assert msgs == [SystemMessage(prompts.EXTRAER_DOCUMENTO), HumanMessage("DNI: 45781236")]  # llaves intactas


def test_with_fallbacks_si_el_llm_falla(monkeypatch):
    from autoland.llm import ask, ask_json, estructurado, prompts
    from autoland.llm.esquemas import ConsultaReserva

    usar(monkeypatch, Roto())
    assert ask(prompts.MENSAJE, "x") == "" and ask_json(prompts.ENTIDAD, "x") == {}
    assert estructurado(prompts.EXTRAER_CONSULTA, "x", ConsultaReserva) is None


# ---------------- salida estructurada (Pydantic) ----------------
def test_salida_estructurada_tolerante(monkeypatch):
    from autoland.llm import estructurado, prompts
    from autoland.llm.esquemas import ConsultaReserva

    usar(monkeypatch, FakeListChatModel(responses=[
        'Claro: {"modelo": "Tucson", "sede": "Trujillo", "canal": "telegrama", "descuento_pct": "8"}']))
    c = estructurado(prompts.EXTRAER_CONSULTA, "x", ConsultaReserva)
    assert isinstance(c, ConsultaReserva)
    assert (c.modelo, c.sede, c.descuento_pct, c.canal) == ("Tucson", "Trujillo", 8.0, None)  # canal inválido -> None


def test_el_llm_propone_y_las_reglas_validan(monkeypatch):
    from autoland.agents.extraccion import extraer_consulta

    usar(monkeypatch, FakeListChatModel(responses=['{"modelo": "tucsón", "sede": "Marte"}']))
    c = extraer_consulta("quiero reservar uno en Piura")
    assert c["modelo"] == "Tucson" and c["sede"] == "Piura"  # modelo del LLM validado; sede inválida -> reglas


# ---------------- RAG ----------------
def test_rag_fragmenta_y_cadena_con_passthrough(monkeypatch):
    from autoland.knowledge import CHUNK_SIZE, cargar_documentos
    from autoland.knowledge.rag import cadena_rag

    docs = cargar_documentos()
    assert docs and all(len(d.page_content) <= CHUNK_SIZE for d in docs)
    usar(monkeypatch, FakeListChatModel(responses=["Atendemos de lunes a sábado de 9:00 a 19:00."]))
    out = cadena_rag().invoke("¿Cuál es el horario de atención?")
    assert out["pregunta"] == "¿Cuál es el horario de atención?"
    assert any("horario" in d.page_content.lower() for d in out["docs"])
    assert out["respuesta"].startswith("Atendemos")


# ---------------- asistente libre + tool calling ----------------
def test_asistente_en_el_chat(chat):
    r = chat("¿Cuál es el horario de atención en las sedes?")
    assert r["mensajes"][-1]["agente"] == "Asistente"
    assert "lunes a sábado" in textos(r)  # mock: sin texto del LLM, responde el respaldo con el dato de las políticas


def test_herramientas_elegidas_por_reglas():
    from autoland.agents import consultor

    r = consultor.responder("¿qué SUV tienen en Piura?")
    assert "crm_inventario" in r["herramientas"] and "Piura" in r["texto"]
    assert [n for n, _ in consultor.llamadas_por_reglas("hola")] == ["politicas_buscar"]  # nada de Corolla en Lima
    assert ("crm_disponibilidad", {"modelo": "RAV4", "sede": "Piura"}) in consultor.llamadas_por_reglas("¿hay RAV4 en Piura?")


def test_respuesta_libre_del_llm(chat, monkeypatch):
    texto = "¡Hola! Qué gusto saludarte. Cuéntame qué tipo de auto buscas y te ayudo a elegir."
    usar(monkeypatch, FakeListChatModel(responses=[texto] * 5))
    r = chat("hola")
    assert r["mensajes"][-1]["agente"] == "Asistente" and r["mensajes"][-1]["texto"] == texto


def test_guardian_descarta_cifras_inventadas_en_respuesta_libre(monkeypatch):
    from autoland.agents import consultor

    usar(monkeypatch, FakeListChatModel(responses=["El Tucson cuesta US$ 99,999 y está en oferta."]))
    r = consultor.responder("¿cuánto cuesta el Tucson?")
    assert not r["libre"] and "99,999" not in r["texto"] and "33,900" in r["texto"]


def test_ciclo_tool_calling_y_guardian_de_hechos(monkeypatch):
    from autoland.agents import consultor

    usar(monkeypatch, Guion(respuestas=[
        AIMessage(content="", tool_calls=[{"name": "crm_precio", "args": {"modelo": "Tucson"}, "id": "c1"}]),
        AIMessage(content="El Tucson cuesta US$ 99,999."),  # cifra inventada
    ]))
    r = consultor.ciclo_tool_calling("¿cuánto cuesta el Tucson?")
    assert r["herramientas"] == ["crm_precio"]
    assert "99,999" not in r["texto"] and "33,900" in r["texto"]  # el guardián descartó la alucinación


def test_corte_de_seguridad_del_ciclo(monkeypatch):
    from autoland.agents import consultor

    llamada = {"name": "politicas_buscar", "args": {"consulta": "garantía"}}
    usar(monkeypatch, Guion(respuestas=[AIMessage(content="", tool_calls=[{**llamada, "id": f"c{i}"}]) for i in range(10)]))
    r = consultor.ciclo_tool_calling("garantía")
    assert len(r["herramientas"]) == 3  # policy.yaml: consultor.max_iteraciones


def test_saludo_de_respaldo(chat):
    from autoland.agents import consultor

    r = chat("hola")  # mock: el LLM no redacta, responde el saludo determinista
    assert r["mensajes"][-1]["agente"] == "Asistente" and "reservar un vehículo" in textos(r)
    assert consultor.cortesia("¡Buenas tardes!") == consultor.SALUDO
    assert consultor.cortesia("muchas gracias, chau") == consultor.DESPEDIDA
    assert consultor.cortesia("hola, ¿cuánto cuesta el Tucson?") is None


def test_guardian_descarta_argumentos_inventados(monkeypatch):
    from autoland.agents import consultor

    usar(monkeypatch, Guion(respuestas=[  # el caso real: «Corolla» en «Lima» sin que el cliente los mencione
        AIMessage(content="", tool_calls=[{"name": "crm_disponibilidad", "args": {"modelo": "Corolla", "sede": "Lima"},
                                           "id": "c1"}]),
        AIMessage(content=""),
    ]))
    r = consultor.ciclo_tool_calling("¿tienen promociones este mes?")
    assert r is None  # la llamada inventada no se ejecutó: no hay datos que mostrar
    assert consultor.argumentos_respaldados({"modelo": "RAV4", "sede": "Piura"}, "¿hay RAV4 en Piura?") == []


def test_parser_de_tool_calls_de_llama():
    from autoland.llm.local_llama import parse_tool_calls

    out = parse_tool_calls('{"name": "crm_precio", "parameters": {"modelo": "Tucson"}}')
    assert out[0]["name"] == "crm_precio" and out[0]["args"] == {"modelo": "Tucson"}
    assert parse_tool_calls("Hola, ¿en qué te ayudo?") == []


# ---------------- LangGraph: subgrafos, update_state, historial, checkpointer ----------------
def test_subgrafo_aisla_el_contexto():
    from autoland.chat import _cfg, _espera_activa, responder
    from autoland.graphs.supervisor import grafo

    tid = "aislamiento-1"
    r = responder(tid, "quiero reservar un Corolla")
    padre = grafo().get_state(_cfg(tid)).values
    _, sub = _espera_activa(tid)
    assert "consulta" not in padre and "expediente" not in padre      # el supervisor no ve el contexto privado
    assert sub.values["consulta"]["modelo"] == "Corolla"              # el subgrafo AG-01 sí
    assert "solicitud" not in sub.values                              # ni datos de AG-02
    assert r["espera"]["roles"] == ["cliente"]


def test_update_state_supervisor_corrige_y_el_flujo_sigue(chat):
    chat("quiero reservar un Corolla")
    assert "Solo asesor" in textos(chat("/corregir sede Piura"))       # el cliente no puede
    chat("/rol asesor")
    assert "Valor inválido" in textos(chat("/corregir sede Marte"))
    r = chat("/corregir sede Piura")
    assert "update_state" in textos(r) and r["espera"]["roles"] == ["cliente"]  # la espera se conserva
    chat("/rol cliente")
    r = chat("listo")
    assert "Precio final" in textos(r) and "Piura" in textos(r)


def test_historial_de_checkpoints(chat):
    chat("quiero reservar un Corolla")
    chat("/rol jefe")
    t = textos(chat("/historial"))
    assert "Checkpoints" in t and "Subgrafo en espera: ag01" in t


def test_checkpointer_configurable(monkeypatch):
    from langgraph.checkpoint.memory import InMemorySaver

    from autoland.graphs.supervisor import checkpointer

    monkeypatch.setenv("CHECKPOINTER", "memory")
    assert isinstance(checkpointer(), InMemorySaver)


def test_streaming_sse():
    from fastapi.testclient import TestClient

    from autoland.api.main import app

    with TestClient(app) as c:
        r = c.post("/api/chat/stream", json={"thread_id": "sse-1", "mensaje": "quiero reservar un Kicks en Lima"})
        eventos = [json.loads(ln[6:]) for ln in r.text.splitlines() if ln.startswith("data: ")]
    assert r.headers["content-type"].startswith("text/event-stream")
    assert eventos[-1]["evento"] == "fin" and eventos[-1]["espera"]
    assert sum(e["evento"] == "mensaje" for e in eventos) >= 3 and "Precio final" in json.dumps(eventos, ensure_ascii=False)


# ---------------- MCP ----------------
def _servidor():
    spec = importlib.util.spec_from_file_location("serve", ROOT / "mcp_servers" / "serve.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_servidor_mcp_consultas_expone_las_herramientas_de_lectura():
    from autoland.tools.registry import HERRAMIENTAS_LECTURA

    s = _servidor().build("consultas")
    nombres = {t.name for t in asyncio.run(s.list_tools())}
    assert nombres == {t.name for t in HERRAMIENTAS_LECTURA}


@pytest.mark.skipif(importlib.util.find_spec("langchain_mcp_adapters") is None, reason="langchain-mcp-adapters")
def test_cliente_mcp_carga_e_invoca_herramientas():
    from autoland.tools import mcp_cliente

    tools = {t.name: t for t in mcp_cliente.herramientas_lectura()}
    assert "politicas_buscar" in tools
    out = mcp_cliente.invocar(tools["politicas_buscar"], {"consulta": "horario de atención"})
    assert "lunes" in json.dumps(out, ensure_ascii=False).lower()


# ---------------- evaluación (LangSmith / LLM-as-judge) ----------------
def test_evaluadores(monkeypatch):
    from autoland.governance.evaluacion import exactitud, juez_llm

    entradas = {"tarea": "intencion", "user": "quiero un crédito"}
    assert exactitud(entradas, {"salida": "credito"}, {"salida": "credito"})["score"] == 1.0
    assert juez_llm(entradas, {"salida": "credito"}, {"salida": "credito"})["score"] is None  # mock: sin juez
    usar(monkeypatch, FakeListChatModel(responses=['{"puntaje": 1, "razon": "coincide"}']))
    v = juez_llm(entradas, {"salida": "credito"}, {"salida": "credito"})
    assert v["score"] == 1 and v["comment"] == "coincide"
