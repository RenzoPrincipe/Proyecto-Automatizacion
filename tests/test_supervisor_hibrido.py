"""Supervisor híbrido (S09 · patrón Supervisor): plan multi-intención, ejecución secuencial, contexto compartido y síntesis.

El camino de una sola intención no cambia: lo cubren test_reserva.py y test_credito.py.
"""
from conftest import textos
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from autoland import llm as llm_mod
from autoland.config import policy
from autoland.domain import TIPO_CAMBIO
from autoland.graphs import supervisor

MULTI = ("Quiero reservar un Corolla en Piura y financiarlo: soy Ana Torres, DNI 45781236, gano 5680 soles, "
         "inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt")


def usar(monkeypatch, respuesta: str):
    monkeypatch.setattr(llm_mod, "get_llm", lambda: FakeListChatModel(responses=[respuesta]))


def test_multi_intencion_reserva_y_credito_del_mismo_vehiculo(chat):
    from autoland.tools import crm

    r = chat(MULTI)
    assert "Plan del supervisor" in textos(r) and r["proceso"] == "reserva+credito"
    assert r["espera"]["roles"] == ["cliente"]                       # AG-01 espera la confirmación
    r = chat("sí, confirmo")
    assert r["desenlace"] == "Reserva confirmada · Crédito aprobado"
    assert r["mensajes"][-1]["agente"] == supervisor.ORQ and "Resumen" in r["mensajes"][-1]["texto"]  # síntesis
    consulta = crm._rows("SELECT vin, precio_final FROM consultas")[0]
    expediente = crm._rows("SELECT vin, monto_financiar FROM expedientes")[0]
    assert expediente["vin"] == consulta["vin"]                       # AG-02 financió el vehículo reservado
    assert expediente["monto_financiar"] == round(consulta["precio_final"] * TIPO_CAMBIO) - 20000


def test_si_la_reserva_no_se_concreta_no_inicia_el_credito(chat):
    from autoland.tools import crm

    chat(MULTI)
    r = chat("no, gracias")
    assert "no inicié la solicitud de crédito" in textos(r)
    assert r["desenlace"] == "Consulta cerrada: reserva liberada · No iniciado: la reserva no se concretó"
    assert crm._rows("SELECT COUNT(*) n FROM expedientes")[0]["n"] == 0


def test_sin_evidencia_de_ambas_intenciones_sigue_el_camino_de_siempre(chat):
    assert supervisor.planificar("quiero reservar un Corolla en Piura, ¿tienen crédito?") is None
    r = chat("quiero reservar un Corolla en Piura, ¿tienen crédito?")
    assert r["desenlace"] == "Intención por aclarar"                  # pide aclaración, como antes


def test_el_llm_propone_y_las_reglas_validan(monkeypatch):
    usar(monkeypatch, '{"tareas": ["reserva", "credito"], "razon": "pide reservar y financiar"}')
    assert supervisor.planificar(MULTI) == ["reserva", "credito"]
    usar(monkeypatch, '{"tareas": ["credito"], "razon": "solo financiamiento"}')
    assert supervisor.planificar(MULTI) is None                        # desacuerdo: no se arriesga
    usar(monkeypatch, '{"tareas": ["reserva", "credito"]}')
    assert supervisor.planificar("¿qué horario tienen?") is None       # el LLM solo no basta: faltan evidencias


def test_interruptor_en_la_politica(monkeypatch):
    monkeypatch.setitem(policy()["supervisor"], "multi_intencion", False)
    assert supervisor.planificar(MULTI) is None


def test_sintesis_con_guardian_de_hechos(monkeypatch):
    st = {"resultados": [
        {"proceso": "reserva", "desenlace": "Reserva confirmada", "resultado": {"precio_final_usd": 20670}},
        {"proceso": "credito", "desenlace": "Crédito aprobado", "resultado": {"cuota": 1511.69}}]}
    cfg = {"configurable": {"thread_id": "sintesis-1"}}
    usar(monkeypatch, "Tu reserva quedó confirmada por US$ 20,670 y tu crédito fue aprobado con una cuota de S/ 1,511.69.")
    assert "20,670" in supervisor.sintesis(st, cfg)["mensajes"][0]["texto"]
    usar(monkeypatch, "Tu reserva quedó confirmada por US$ 19,000 y tu crédito fue aprobado con una cuota baja.")
    out = supervisor.sintesis(st, cfg)
    assert "19,000" not in out["mensajes"][0]["texto"] and out["mensajes"][0]["texto"].startswith("Resumen")
    assert out["desenlace"] == "Reserva confirmada · Crédito aprobado"
