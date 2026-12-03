"""ORQUESTADOR — supervisor LangGraph (StateGraph), patrón multiagente Supervisor HÍBRIDO (S09).

                 ┌──────────────┐  plan (LLM propone · reglas validan) / intención (decide_texto + HITL)
    START ──────▶│ orquestador  │──────────────┬──────────────┬──────────────┬──────────────┐
                 └──────────────┘              ▼              ▼              ▼              ▼
                                   ag01 (subgrafo AG-01)  ag02 (subgrafo)  general       analista (Deep Agent)
                                               └──────┬───────┘          (tools+RAG)          │
                                                      ▼                       │               │
                                               coordinador ──▶ siguiente tarea del plan       │
                                                      │ (varias tareas)       │               │
                                                      ▼                       ▼               ▼
                                                  sintesis ─────────────────▶ END ◀───────────┘

- Supervisor híbrido: si un mensaje trae DOS intenciones («reservo el Corolla y lo financio»), el LLM propone el
  plan (salida estructurada PlanSupervisor) y las reglas lo validan (evidencia de ambas); se ejecutan EN SECUENCIA
  (reserva → crédito), el supervisor comparte el vehículo reservado con AG-02 y al final sintetiza el resultado.
  Si el LLM no confirma o falta evidencia, el mensaje sigue el camino de un solo especialista (como antes).
- Delegación: el supervisor decide a qué especialista(s) va el mensaje.
- Aislamiento de contexto: AG-01 y AG-02 son subgrafos con estado privado (graphs/state.py).
- Ejecución paralela: dentro de cada subgrafo, Send lanza los subagentes en paralelo.
- Estado persistente con checkpointer (memoria por conversación = thread_id); HITL con interrupt.
La intención la decide la capa de decisión calibrada (cabeza / Llama 3.2 / reglas) y no un
prompt libre: una probabilidad nunca concede autorización (configs/policy.yaml).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from dataclasses import replace
from functools import lru_cache
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from autoland import governance as gov
from autoland.agents import consultor
from autoland.config import env, settings
from autoland.config import policy
from autoland.decision import decide_booleano, decide_texto
from autoland.decision.politica import puede
from autoland.graphs import credito, reserva
from autoland.graphs.state import ORQ, Estado, m, nota, thread
from autoland.llm import ask, estructurado, prompts
from autoland.llm.esquemas import PlanSupervisor
from autoland.textutil import norm
from autoland.tools import crm

log = logging.getLogger(__name__)
ESPECIALISTAS = {"reserva": "ag01", "credito": "ag02"}
NOMBRES = {"reserva": "AG-01 reserva", "credito": "AG-02 crédito"}
# tarea -> (tarea de la que depende, desenlace requerido): el crédito financia el vehículo reservado
DEPENDE = {"credito": ("reserva", "Reserva confirmada")}


# ---------------- supervisor híbrido: el LLM propone el plan, las reglas lo validan ----------------
_SENAL_CREDITO = (r"credito|financ|prestamo|cuota|inicial|\bdni\b|\bgano\b|sueldo|ingreso|boleta|"
                  r"\b\d{1,2} meses\b|evaluacion crediticia")
_SENAL_RESERVA = (r"reserv|separ|apart|compr|\b(auto|autos|carro|carros|vehiculo|vehiculos|camioneta|camionetas|suv|"
                  r"sedan|pickup|seminuevo|0 ?km)\b")
# Pide consejo u opinión, no un trámite («recomiéndame un auto…», «¿cuál me conviene?», «si fueras un auto…»)
_PIDE_CONSEJO = (r"recomien|recomend|aconsej|sugier|sugerenc|conviene|cual (es )?(el |la )?mejor|que opinas|"
                 r"\bsi (fueras|fuera|tuvieras|pudieras)\b|\bimagina")
_PIDE_TRAMITE = r"reserv|separ|apart|credito|financ|prestamo"


_PREGUNTA = re.compile(r"\?|^\W*(puedo|se puede|como|cuales|cual|que|cuanto|cuanta|hay|tienen|aceptan|necesito saber)\b")
_PIDE_YA = re.compile(r"\b(quiero|deseo|quisiera|solicito|me gustaria|vengo a|necesito) (reservar|separar|apartar|comprar|"
                      r"financiar|un credito|una reserva|el credito|un prestamo|solicitar)\b|\b\d{8,9}\b")


def pregunta_informativa(texto: str) -> bool:
    """A15: «¿puedo sacar crédito siendo independiente?» pregunta, no pide: la responde el asistente y luego invita."""
    t = norm(texto)
    return bool(_PREGUNTA.search(t)) and not _PIDE_YA.search(t)


def senales_de_tramite(texto: str, intencion: str | None = None) -> bool:
    """¿El mensaje trae señales concretas del trámite? Sin `intencion`: de cualquiera de los dos.

    Con `intencion`, exige las señales de ESE trámite: un crédito necesita vocabulario de crédito («banco» solo no
    basta: «un auto para robar un banco») y una reserva un verbo de reserva/compra, un tipo de vehículo o un modelo.
    Un pedido de consejo u opinión sin verbo de trámite («recomiéndame un auto para…») es una consulta."""
    from autoland.agents.extraccion import buscar_modelo

    t = norm(texto)
    if re.search(_PIDE_CONSEJO, t) and not re.search(_PIDE_TRAMITE, t):
        return False
    credito = bool(re.search(_SENAL_CREDITO, t))
    reserva = bool(re.search(_SENAL_RESERVA, t)) or buscar_modelo(texto) is not None
    return {"credito": credito, "reserva": reserva}.get(intencion, credito or reserva)


def evidencia_reglas(texto: str) -> dict[str, bool]:
    """Evidencia determinista de cada intención: palabra clave + al menos un dato concreto de esa intención."""
    from autoland.agents.extraccion import buscar_modelo, reglas_solicitud

    t = norm(texto)
    s = reglas_solicitud(texto)
    return {"reserva": bool(re.search(r"reserv|separ|apart", t)) and buscar_modelo(texto) is not None,
            "credito": bool(re.search(r"credito|financ|prestamo", t))
            and any(s.get(k) for k in ("dni", "ingreso_mensual", "cuota_inicial", "plazo_meses"))}


def planificar(texto: str, thread_id: str = "-") -> list[str] | None:
    """Plan multi-intención ['reserva', 'credito'] o None (el mensaje sigue el camino de un solo especialista).

    Las reglas exigen evidencia de AMBAS intenciones. El LLM (salida estructurada PlanSupervisor) confirma el plan;
    si el LLM no está disponible manda la evidencia de reglas, y si contradice a las reglas no se arriesga:
    se usa el camino de siempre (que pide aclaración cuando la intención es ambigua)."""
    if not policy()["supervisor"]["multi_intencion"]:
        return None
    ev = evidencia_reglas(texto)
    if not (ev["reserva"] and ev["credito"]):
        return None
    propuesta = estructurado(prompts.SUPERVISOR, texto, PlanSupervisor)
    llm = [t for t in (propuesta.tareas or []) if t != "otro"] if propuesta else None
    acuerdo = llm is None or set(llm) == {"reserva", "credito"}
    dec = decide_booleano("multi_intencion", acuerdo, evidencia={"reglas": ev, "llm": llm,
                                                                  "razon": propuesta.razon if propuesta else None})
    gov.registrar_decision(thread_id, dec)
    gov.trazar(thread_id, "supervisor", "planificar", ORQ, "plan_multi_intencion",
               {"reglas": ev, "llm": llm, "ruta": dec.ruta})
    return ["reserva", "credito"] if dec.ruta == "auto" else None   # la reserva primero: el crédito financia ese vehículo


def orquestador(st: Estado, config) -> Command[Literal["ag01", "ag02", "general", "analista", "__end__"]]:
    if st.get("modo") == "investigar":  # pregunta de gestión del personal -> analista virtual (Deep Agent)
        return Command(update={"proceso": "investigacion", "desenlace": ""}, goto="analista")
    texto = f"{st.get('previo', '')} {st.get('entrada', '')}".strip()
    nuevo = {"plan": [], "resultados": [], "resultado": {}, "contexto": {}, "actual": ""}  # cada mensaje nuevo empieza limpio
    plan = planificar(texto, thread(config))
    if plan:
        primero, resto = plan[0], plan[1:]
        return Command(update={**nuevo, "previo": "", "entrada": texto, "proceso": "+".join(plan), "desenlace": "",
                               "actual": primero, "plan": resto,
                               "mensajes": [nota("Plan del supervisor: " + " → ".join(
                                   f"{i}) {NOMBRES[t]}" for i, t in enumerate(plan, 1)) + " (uno tras otro).", ORQ)]},
                       goto=ESPECIALISTAS[primero])
    dec = decide_texto("intencion", texto)
    if dec.opcion != "credito" and re.search(r"financ|credito|prestamo", norm(texto)) and             crm.reserva_confirmada(thread(config)):  # A12: «financiar lo que reservé» con una reserva confirmada aquí
        dec = replace(dec, opcion="credito", ruta="auto")
    gov.registrar_decision(thread(config), dec)
    gov.trazar(thread(config), "supervisor", "orquestador", ORQ, "intencion",
               {"opcion": dec.opcion, "p": dec.p, "ruta": dec.ruta, "backend": dec.backend})
    if dec.opcion in ESPECIALISTAS and (not senales_de_tramite(texto, dec.opcion) or pregunta_informativa(texto)):
        # La cabeza propone, las reglas validan: sin señales de ESE trámite («¿va a llover mañana en Lima?», «Buenas
        # tardes», «recomiéndame un auto para…») no se abre AG-01/AG-02 aunque la confianza sea alta; lo atiende el
        # asistente, que puede derivar luego.
        dec = replace(dec, opcion="consulta")
    elif dec.ruta != "auto" and dec.opcion in ESPECIALISTAS:  # duda real entre trámites: se pregunta antes de abrir uno
        return Command(update={**nuevo, "previo": texto, "desenlace": "Intención por aclarar", "mensajes": [m(
            ORQ, "¿Me confirmas si deseas reservar un vehículo o solicitar un crédito vehicular?")]}, goto=END)
    destino = ESPECIALISTAS.get(dec.opcion, "general")
    # El especialista recibe por su esquema de Entrada el texto completo (incluido el previo ambiguo).
    return Command(update={**nuevo, "actual": dec.opcion if destino != "general" else "",
                           "previo": "", "entrada": texto, "proceso": dec.opcion, "desenlace": "",
                           "mensajes": [nota(f"Intención: {dec.opcion} · p={dec.p:.2f} ({dec.backend}) → "
                                             f"{ {'reserva': 'AG-01', 'credito': 'AG-02'}.get(dec.opcion, 'consulta general')}", ORQ)]},
                   goto=destino)


def coordinador(st: Estado, config) -> Command[Literal["ag01", "ag02", "sintesis", "__end__"]]:
    """Recibe a cada especialista al terminar: guarda su resultado y lanza la siguiente tarea del plan, comparte
    el contexto (p. ej. el vehículo reservado) y, si hubo más de una tarea, pasa a la síntesis.
    Con una sola tarea termina sin cambiar nada (mismo comportamiento de siempre)."""
    hecho = {"proceso": st.get("actual") or st.get("proceso") or "", "desenlace": st.get("desenlace") or "",
             "resultado": st.get("resultado") or {}}
    resultados = [*(st.get("resultados") or []), hecho]
    plan = st.get("plan") or []
    if plan and plan[0] in DEPENDE and hecho["proceso"] == DEPENDE[plan[0]][0] and hecho["desenlace"] != DEPENDE[plan[0]][1]:
        # El crédito era para el vehículo que se iba a reservar: si la reserva no se concretó, no se inicia.
        omitida = plan[0]
        gov.trazar(thread(config), "supervisor", "coordinador", ORQ, "tarea_omitida",
                   {"tarea": omitida, "motivo": hecho["desenlace"]})
        resultados.append({"proceso": omitida, "desenlace": "No iniciado: la reserva no se concretó", "resultado": {}})
        return Command(update={"resultados": resultados, "plan": [], "mensajes": [m(
            ORQ, "Como la reserva no se concretó, no inicié la solicitud de crédito. Si deseas financiar otro vehículo, "
                 "escríbeme y lo vemos.")]}, goto="sintesis")
    if plan:
        siguiente = plan[0]
        gov.trazar(thread(config), "supervisor", "coordinador", ORQ, "siguiente_tarea",
                   {"terminada": hecho["proceso"], "desenlace": hecho["desenlace"], "siguiente": siguiente})
        return Command(update={"resultados": resultados, "plan": plan[1:], "actual": siguiente, "resultado": {},
                               "contexto": {**(st.get("contexto") or {}), **hecho["resultado"]}, "desenlace": "",
                               "mensajes": [nota(f"✔ {NOMBRES.get(hecho['proceso'], hecho['proceso'])}: {hecho['desenlace']}. "
                                                 f"Sigue: {NOMBRES[siguiente]}.", ORQ)]},
                       goto=ESPECIALISTAS[siguiente])
    if len(resultados) > 1:
        return Command(update={"resultados": resultados}, goto="sintesis")
    return Command(update={"resultados": resultados}, goto=END)


def _cifras(texto: str) -> set[str]:
    return {re.sub(r"\D", "", c) for c in re.findall(r"\d[\d,\.]*", texto or "") if re.sub(r"\D", "", c)}


def sintesis(st: Estado, config) -> dict:
    """El supervisor sintetiza el resultado de todos los especialistas (LLM con guardián de hechos; si no, plantilla)."""
    from autoland.agents.conversacional import _parece_texto

    resultados = st.get("resultados") or []
    base = "Resumen de tu solicitud:\n" + "\n".join(
        f"• {NOMBRES.get(r['proceso'], r['proceso'])}: {r['desenlace'] or 'en curso'}" for r in resultados)
    contexto = json.dumps([{"tramite": NOMBRES.get(r["proceso"], r["proceso"]), "desenlace": r["desenlace"], **r["resultado"]}
                           for r in resultados], ensure_ascii=False, default=str)
    texto = ask(prompts.SINTESIS, f"Contexto: {contexto}")
    fuente = re.sub(r"\D", "", contexto)
    if not (texto and 20 <= len(texto) <= 600 and _parece_texto(texto) and all(c in fuente for c in _cifras(texto))):
        texto = base
    desenlace = " · ".join(r["desenlace"] for r in resultados if r["desenlace"])
    gov.trazar(thread(config), "supervisor", "sintesis", ORQ, "sintesis", {"tramites": [r["proceso"] for r in resultados]})
    return {"mensajes": [m(ORQ, texto)], "desenlace": desenlace}


def _respaldo_lineal(pregunta: str, docs: list) -> str:
    """Sin LLM: devuelve la línea del contexto que más se parece a la pregunta."""
    if not docs:
        return ("Puedo ayudarte a reservar un vehículo (dime modelo y sede) o a solicitar un crédito "
                "vehicular (nombre, DNI, ingreso, modelo, inicial, plazo y documentos).")
    q = {w for w in norm(pregunta).split() if len(w) > 3}
    lineas = [ln.strip("- ") for d in docs for ln in d.page_content.splitlines() if ln.strip() and not ln.startswith("#")]
    linea = max(lineas, key=lambda ln: sum(w[:5] in norm(ln) for w in q))
    return f"{linea}\n\n{consultor.CIERRE}"


def general(st: Estado, config) -> dict:
    """Consultas generales: 1) asistente libre con datos de herramientas · 2) cadena RAG (LCEL) · 3) respaldo."""
    pregunta = st.get("entrada", "")
    r = consultor.responder(pregunta, thread(config))
    if r:
        return {"mensajes": [m("Asistente", r["texto"])], "desenlace": "Consulta general atendida"}
    from autoland.knowledge.rag import cadena_rag

    salida = cadena_rag().invoke(pregunta)
    texto = salida["respuesta"] or _respaldo_lineal(pregunta, salida["docs"])
    return {"mensajes": [m("Asistente · RAG", texto)], "desenlace": "Consulta general atendida"}


def analista(st: Estado, config) -> dict:
    """Analista virtual (Deep Agent): planifica, delega en subagentes y entrega un informe. Solo personal."""
    from autoland.agents import analista as deep

    if not puede(st.get("rol", "cliente"), "investigar"):
        return {"mensajes": [nota("El analista virtual es solo para asesor, jefe o analista.", ORQ)],
                "desenlace": "Investigación no autorizada"}
    r = deep.investigar(st.get("entrada", ""), thread(config))
    detalle = (f"Plan: {len(r['plan'])} pasos · herramientas de datos: {', '.join(dict.fromkeys(r['herramientas'])) or '—'}"
               f" · archivos: {', '.join(r['archivos']) or '—'}"
               + (" · informe determinista (el modelo no entregó un informe con cifras respaldadas)" if r["respaldo"] else "")
               + (f" · freno: {r['parada']}" if r.get("parada") not in (None, "completo") else ""))
    return {"mensajes": [nota(detalle, deep.AGENTE), m(deep.AGENTE, r["texto"])], "desenlace": "Investigación entregada"}


def construir(checkpointer=None):
    g = StateGraph(Estado)
    g.add_node("orquestador", orquestador)
    g.add_node("general", general)
    g.add_node("analista", analista)          # Deep Agent (deepagents sobre LangGraph)
    g.add_node("ag01", reserva.subgrafo())   # subgrafo: hereda el checkpointer del supervisor
    g.add_node("ag02", credito.subgrafo())
    g.add_node("coordinador", coordinador)   # recibe a cada especialista: siguiente tarea del plan o fin
    g.add_node("sintesis", sintesis)         # resumen de varias tareas (multi-intención)
    g.add_edge(START, "orquestador")
    for n in ("ag01", "ag02"):
        g.add_edge(n, "coordinador")
    for n in ("general", "analista", "sintesis"):
        g.add_edge(n, END)
    return g.compile(checkpointer=checkpointer, name="supervisor_autoland")


def checkpointer():
    """CHECKPOINTER=sqlite (por defecto) | memory | postgres (POSTGRES_URI, en AWS). Misma interfaz."""
    tipo = env("CHECKPOINTER", "sqlite").lower()
    if tipo == "postgres":
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg import Connection

        conn = Connection.connect(env("POSTGRES_URI"), autocommit=True, prepare_threshold=0)
        saver = PostgresSaver(conn)
        saver.setup()
        return saver
    if tipo == "sqlite":
        try:
            from langgraph.checkpoint.sqlite import SqliteSaver

            return SqliteSaver(sqlite3.connect(settings.runtime_dir / "checkpoints.sqlite", check_same_thread=False))
        except ImportError:  # pragma: no cover
            log.warning("langgraph-checkpoint-sqlite no instalado; uso memoria")
    from langgraph.checkpoint.memory import InMemorySaver

    return InMemorySaver()


@lru_cache(maxsize=1)
def grafo():
    return construir(checkpointer())
