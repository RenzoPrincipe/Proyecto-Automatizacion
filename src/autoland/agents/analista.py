"""ANALISTA VIRTUAL — Deep Agent (S09 · Capa 4, "Agent Harness") para el personal de Autoland.

Responde preguntas abiertas de gestión («¿por qué cayeron las reservas en Piura?») con el ciclo
de un Deep Agent (paquete `deepagents`, construido sobre LangGraph):

- Planeación profunda:        write_todos (TodoListMiddleware) — el plan queda en el estado.
- Sistema de archivos virtual: write_file / read_file / ls / grep sobre StateBackend (vive en el
                               estado del agente; no toca el disco). Sin `execute` ni `delete`.
- Subagentes:                 task -> 'datos-crm', 'auditor-decisiones', 'politicas', cada uno con
                               su contexto aislado y sus propias herramientas.

Reglas del proyecto que se mantienen:
- SOLO LECTURA y solo cifras agregadas (sin DNI ni nombres): no puede bloquear, enviar ni cambiar nada.
  Toda acción sugerida es una recomendación para que la apruebe una persona.
- Solo para el personal (permiso `investigar` en policy.yaml); el cliente no lo ve.
- Guardián de hechos: toda cifra del informe debe salir de una herramienta de datos. Si no, o si el
  modelo no responde, se entrega el informe determinista (el flujo nunca depende de una alucinación).
- Modelo: Llama 3.2 3B no basta para planes largos; ANALISTA_MODEL / ANALISTA_ENDPOINT_URL permiten
  usar un modelo más capaz solo para este agente (por defecto, el mismo get_llm()).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from autoland import governance as gov
from autoland import llm as _llm
from autoland.config import env, policy
from autoland.knowledge.pii import enmascarar
from autoland.llm import prompts
from autoland.tools import crm
from autoland.tools.registry import politicas_buscar

log = logging.getLogger(__name__)
AGENTE = "Analista virtual · Deep Agent"
# Herramientas del harness (planificación, archivos, delegación): no son fuente de cifras para el guardián
HERRAMIENTAS_HARNESS = {"write_todos", "task", "ls", "read_file", "write_file", "edit_file", "glob", "grep"}
ARCHIVOS_PERMITIDOS = ["ls", "read_file", "write_file", "edit_file", "glob", "grep"]  # sin execute ni delete


# ---------------- herramientas de datos (solo lectura, agregadas, sin datos personales) ----------------
def _filas(sql: str, args: tuple = ()) -> list[dict]:
    return [dict(r) for r in crm.conn().execute(sql, args).fetchall()]


class PorConsultas(BaseModel):
    por: Literal["sede", "estado", "modelo", "canal"] = Field(description="Campo por el que se agrupa")
    sede: str | None = Field(None, description="Filtrar por sede (opcional)")


@tool("consultas_agrupadas", args_schema=PorConsultas)
def consultas_agrupadas(por: str, sede: str | None = None) -> list[dict]:
    """[CRM · lectura] Consultas de reserva agrupadas: total, confirmadas, liberadas y descuento promedio."""
    por = PorConsultas(por=por).por  # lista blanca: el nombre de columna nunca viene libre del modelo
    filtro, args = ("WHERE sede=?", (sede,)) if sede else ("", ())
    return _filas(f"SELECT {por} AS valor, COUNT(*) AS total, SUM(estado='confirmada') AS confirmadas, "
                  f"SUM(estado='liberada') AS liberadas, ROUND(AVG(descuento_pct), 1) AS descuento_promedio "
                  f"FROM consultas {filtro} GROUP BY {por} ORDER BY total DESC", args)


class PorExpedientes(BaseModel):
    por: Literal["estado", "entidad", "modelo", "plazo_meses"] = Field(description="Campo por el que se agrupa")


@tool("expedientes_agrupados", args_schema=PorExpedientes)
def expedientes_agrupados(por: str) -> list[dict]:
    """[CRM · lectura] Expedientes de crédito agrupados: total y monto promedio a financiar (S/)."""
    por = PorExpedientes(por=por).por
    return _filas(f"SELECT {por} AS valor, COUNT(*) AS total, ROUND(AVG(monto_financiar)) AS monto_promedio "
                  f"FROM expedientes GROUP BY {por} ORDER BY total DESC")


class PorInventario(BaseModel):
    por: Literal["sede", "segmento", "estado", "modelo"] = Field(description="Campo por el que se agrupa")


@tool("inventario_agrupado", args_schema=PorInventario)
def inventario_agrupado(por: str) -> list[dict]:
    """[CRM · lectura] Inventario agrupado: total y unidades disponibles."""
    por = PorInventario(por=por).por
    return _filas(f"SELECT {por} AS valor, COUNT(*) AS total, SUM(estado='disponible') AS disponibles "
                  f"FROM inventario GROUP BY {por} ORDER BY total DESC")


@tool("crm_resumen")
def crm_resumen() -> dict:
    """[CRM · lectura] Panorama general: consultas, expedientes e inventario por estado y últimas alertas."""
    r = crm.resumen()
    r["alertas"] = [{**a, "texto": enmascarar(a["texto"])} for a in r["alertas"]]
    return r


class PorTipo(BaseModel):
    tipo: str | None = Field(None, description="intencion, confirmacion, aprobacion_humana, alternativa, entidad... (opcional)")


@tool("decisiones_resumen", args_schema=PorTipo)
def decisiones_resumen(tipo: str | None = None) -> list[dict]:
    """[Gobierno · lectura] Decisiones del sistema por tipo y ruta (auto / revisión humana / escala) con p promedio."""
    filtro, args = ("WHERE tipo=?", (tipo,)) if tipo else ("", ())
    return gov.consulta(f"SELECT tipo, ruta, COUNT(*) AS total, ROUND(AVG(p), 3) AS p_promedio FROM decisiones {filtro} "
                        "GROUP BY tipo, ruta ORDER BY tipo, total DESC", args)


@tool("feedback_resumen")
def feedback_resumen() -> list[dict]:
    """[Gobierno · lectura] Respuestas humanas en las compuertas HITL: total y tasa de acierto del modelo por tipo."""
    return gov.consulta("SELECT tipo, COUNT(*) AS total, ROUND(AVG(acierto), 3) AS tasa_acierto FROM feedback GROUP BY tipo")


class PorProceso(BaseModel):
    proceso: str | None = Field(None, description="reserva, credito, supervisor, consulta o chat (opcional)")


@tool("trazas_eventos", args_schema=PorProceso)
def trazas_eventos(proceso: str | None = None) -> list[dict]:
    """[Gobierno · lectura] Eventos más frecuentes de las trazas (sin su contenido), por nodo y evento."""
    filtro, args = ("WHERE proceso=?", (proceso,)) if proceso else ("", ())
    return gov.consulta(f"SELECT proceso, nodo, evento, COUNT(*) AS total FROM trazas {filtro} "
                        "GROUP BY proceso, nodo, evento ORDER BY total DESC LIMIT 25", args)


HERRAMIENTAS_DATOS = [consultas_agrupadas, expedientes_agrupados, inventario_agrupado, crm_resumen,
                      decisiones_resumen, feedback_resumen, trazas_eventos, politicas_buscar]


# ---------------- construcción del Deep Agent ----------------
def modelo_analista():
    """Modelo del analista: ANALISTA_MODEL ('proveedor:modelo', p. ej. anthropic:...), ANALISTA_ENDPOINT_URL
    (OpenAI-compatible, p. ej. un Llama 70B en vLLM) o, por defecto, el mismo get_llm() del proyecto."""
    if env("ANALISTA_MODEL"):
        from langchain.chat_models import init_chat_model

        return init_chat_model(env("ANALISTA_MODEL"), temperature=0)
    if env("ANALISTA_ENDPOINT_URL"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(base_url=env("ANALISTA_ENDPOINT_URL"), model=env("ANALISTA_ENDPOINT_MODEL"),
                          api_key=env("ANALISTA_API_KEY", "not-needed"), temperature=0)
    return _llm.get_llm()


def _archivos(backend) -> list:
    from deepagents import FilesystemMiddleware

    return [FilesystemMiddleware(backend=backend, tools=ARCHIVOS_PERMITIDOS)]


def prompt_activo(version: str | None = None) -> str:
    """Prompt del agente: `[analista.prompt]` (v1 o v2 de 12 bloques). Se cambia solo con la medición (DA-09)."""
    v = version or policy()["analista"].get("prompt", "v1")
    return prompts.ANALISTA_V2 if v == "v2" else prompts.ANALISTA_V1


def construir(modelo=None, version: str | None = None):
    """Deep Agent con planificación, sistema de archivos virtual y tres subagentes especialistas."""
    from deepagents import create_deep_agent
    from deepagents.backends import StateBackend
    from langchain.agents.middleware import TodoListMiddleware

    backend = StateBackend()
    subagentes = [
        {"name": "datos-crm", "description": "Cifras de consultas de reserva, expedientes de crédito e inventario.",
         "system_prompt": prompts.SUB_DATOS_CRM, "middleware": _archivos(backend),
         "tools": [consultas_agrupadas, expedientes_agrupados, inventario_agrupado, crm_resumen]},
        {"name": "auditor-decisiones", "description": "Decisiones automáticas vs. revisión humana, feedback HITL y trazas.",
         "system_prompt": prompts.SUB_AUDITOR, "middleware": _archivos(backend),
         "tools": [decisiones_resumen, feedback_resumen, trazas_eventos]},
        {"name": "politicas", "description": "Reglas comerciales y de crédito vigentes (RAG sobre las políticas).",
         "system_prompt": prompts.SUB_POLITICAS, "middleware": _archivos(backend), "tools": [politicas_buscar]},
    ]
    return create_deep_agent(
        model=modelo or modelo_analista(), tools=[crm_resumen], system_prompt=prompt_activo(version),
        subagents=subagentes, backend=backend, name="analista_virtual",
        middleware=[TodoListMiddleware(), *_archivos(backend)])


# ---------------- guardián de hechos ----------------
class _Recolector(BaseCallbackHandler):
    """Junta la salida de cada herramienta de DATOS (también la de los subagentes) para validar las cifras."""

    def __init__(self) -> None:
        self.nombres: dict[Any, str] = {}
        self.salidas: list[str] = []
        self.usadas: list[str] = []

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs) -> None:
        self.nombres[run_id] = (serialized or {}).get("name") or kwargs.get("name") or ""

    def on_tool_end(self, output, *, run_id, **kwargs) -> None:
        nombre = self.nombres.get(run_id, "")
        if nombre and nombre not in HERRAMIENTAS_HARNESS:
            self.usadas.append(nombre)
            self.salidas.append(str(getattr(output, "content", output)))


# ---------------- los 4 frenos (S11): pasos, tokens, profundidad y terminación ----------------
class PresupuestoAgotado(RuntimeError):
    """Freno 2: la ejecución superó `[analista.max_tokens]`."""


class DelegacionProfunda(RuntimeError):
    """Freno 3: un sub-agente intentó delegar (`task` dentro de `task`)."""


class BucleDeHerramientas(RuntimeError):
    """Parte del freno 2: la misma herramienta con los mismos argumentos 3 veces es un bucle (gasto sin avance)."""


class _Frenos(BaseCallbackHandler):
    """Cuenta los tokens de cada llamada al modelo y vigila la profundidad de delegación. `raise_error` hace que
    el corte detenga de verdad la ejecución (si no, LangChain solo registraría el error del callback)."""

    raise_error = True

    def __init__(self, max_tokens: int, max_profundidad: int) -> None:
        self.max_tokens, self.max_profundidad = max_tokens, max_profundidad
        self.tokens = 0
        self.padres: dict[Any, Any] = {}
        self.tareas: set = set()
        self.profundidad_max = 0
        self.llamadas: dict[str, int] = {}

    def _padre(self, run_id, parent_run_id) -> None:
        self.padres[run_id] = parent_run_id

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kw) -> None:
        self._padre(run_id, parent_run_id)

    def on_chat_model_start(self, serialized, messages, *, run_id, parent_run_id=None, **kw) -> None:
        self._padre(run_id, parent_run_id)

    def on_llm_end(self, response, *, run_id, **kw) -> None:
        for gens in response.generations or []:
            for g in gens:
                uso = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                self.tokens += int(uso.get("total_tokens") or 0) or len(getattr(g, "text", "") or "") // 4
        if self.tokens > self.max_tokens:
            raise PresupuestoAgotado(f"{self.tokens} tokens > {self.max_tokens}")

    def on_tool_start(self, serialized, input_str, *, run_id, parent_run_id=None, **kw) -> None:
        self._padre(run_id, parent_run_id)
        nombre = (serialized or {}).get("name") or kw.get("name") or ""
        clave = f"{nombre}:{input_str}"
        self.llamadas[clave] = self.llamadas.get(clave, 0) + 1
        if nombre not in HERRAMIENTAS_HARNESS and self.llamadas[clave] >= 3:
            raise BucleDeHerramientas(f"{nombre} repetida {self.llamadas[clave]} veces con los mismos argumentos")
        if nombre != "task":
            return
        nivel, actual = 1, parent_run_id
        while actual is not None:  # ¿esta delegación ocurre dentro de otra?
            nivel += actual in self.tareas
            actual = self.padres.get(actual)
        self.tareas.add(run_id)
        self.profundidad_max = max(self.profundidad_max, nivel)
        if nivel > self.max_profundidad:
            raise DelegacionProfunda(f"delegación de nivel {nivel} > {self.max_profundidad}")


def _cifras(texto: str) -> set[str]:
    return {re.sub(r"\D", "", c) for c in re.findall(r"\d[\d,\.]*", texto or "") if re.sub(r"\D", "", c)}


def respaldado(informe: str, salidas: list[str], pregunta: str) -> bool:
    fuente = re.sub(r"\D", "", " ".join(salidas) + " " + pregunta)
    return all(c in fuente for c in _cifras(informe))


def informe_respaldo() -> str:
    """Informe determinista con las cifras agregadas del CRM y de las decisiones."""
    r = crm.resumen()

    def fila(items):
        return ", ".join(f"{i['estado']} {i['n']}" for i in items) or "sin registros"

    dec = gov.consulta("SELECT ruta, COUNT(*) AS n FROM decisiones GROUP BY ruta")
    rutas = {d["ruta"]: d["n"] for d in dec}
    total = sum(rutas.values())
    return (f"Consultas de reserva por estado: {fila(r['consultas'])}.\n"
            f"Expedientes de crédito por estado: {fila(r['expedientes'])}.\n"
            f"Inventario por estado: {fila(r['inventario'])}.\n"
            f"Decisiones del sistema: {total} en total; automáticas {rutas.get('auto', 0)}, "
            f"en revisión humana {rutas.get('revision', 0)}, escaladas {rutas.get('escala', 0)}.")


# ---------------- punto de entrada ----------------
def investigar(pregunta: str, thread_id: str = "-", modelo=None, version: str | None = None) -> dict:
    """Ejecuta el Deep Agent. Devuelve {texto, plan, archivos, herramientas, respaldo}."""
    from langgraph.errors import GraphRecursionError

    pregunta = enmascarar(pregunta)
    pol = policy()["analista"]
    rec = _Recolector()
    frenos = _Frenos(pol.get("max_tokens", 40000), pol.get("max_profundidad", 1))
    salida: dict = {}
    parada = "completo"
    try:
        agente = construir(modelo, version)
        # stream: si un freno corta, se conserva el último estado (plan, archivos, borrador) para la terminación
        for estado in agente.stream({"messages": [{"role": "user", "content": entrada_delimitada(pregunta)}]},
                                    config={"callbacks": [rec, frenos], "recursion_limit": pol["max_pasos"],
                                            "run_name": "analista_virtual", "metadata": {"thread_id": thread_id}},
                                    stream_mode="values"):
            salida = estado
    except GraphRecursionError:
        parada = "max_pasos"            # freno 1
    except PresupuestoAgotado:
        parada = "presupuesto_tokens"   # freno 2
    except DelegacionProfunda:
        parada = "profundidad"          # freno 3
    except BucleDeHerramientas:
        parada = "bucle"                # freno 2 (gasto sin avance)
    except Exception as e:  # el agente nunca tumba el chat
        parada = "error"
        log.warning("Analista virtual no disponible: %s", e)
        gov.trazar(thread_id, "analista", "investigar", AGENTE, "error", {"error": repr(e)})
    if parada != "completo":
        gov.trazar(thread_id, "analista", "investigar", AGENTE, "freno", {"motivo": parada, "tokens": frenos.tokens})
    mensajes = salida.get("messages") or []
    final = (mensajes[-1].text or "").strip() if mensajes and getattr(mensajes[-1], "type", "") == "ai" else ""
    archivos = salida.get("files") or {}
    if not final and "/informe.md" in archivos:
        contenido = archivos["/informe.md"]
        contenido = contenido.get("content", "") if isinstance(contenido, dict) else contenido
        final = "\n".join(contenido) if isinstance(contenido, list) else str(contenido)
    plan = [t.get("content", "") for t in salida.get("todos") or []]
    usar_respaldo = not final or not respaldado(final, rec.salidas, pregunta)
    if final and usar_respaldo:
        gov.trazar(thread_id, "analista", "investigar", AGENTE, "guardian_hechos", {"descartado": True})
    # freno 4 · política de terminación: el mejor informe verificable (el del agente si sus cifras están respaldadas;
    # si no, o si se cortó, el informe determinista)
    texto = informe_respaldo() if usar_respaldo else enmascarar(final)
    gov.trazar(thread_id, "analista", "investigar", AGENTE, "informe",
               {"plan": len(plan), "archivos": sorted(archivos), "herramientas": rec.usadas, "respaldo": usar_respaldo,
                "parada": parada, "tokens": frenos.tokens, "profundidad": frenos.profundidad_max})
    return {"texto": texto, "plan": plan, "archivos": sorted(archivos), "herramientas": rec.usadas,
            "respaldo": usar_respaldo, "parada": parada, "tokens": frenos.tokens, "propio": final}


def entrada_delimitada(pregunta: str) -> str:
    """Contenido no confiable delimitado y declarado como dato (S11, bloque «contenido no confiable»)."""
    limpia = pregunta.replace("<consulta>", "").replace("</consulta>", "")
    return f"<consulta>\n{limpia}\n</consulta>"


def a_json(r: dict) -> str:
    return json.dumps(r, ensure_ascii=False)
