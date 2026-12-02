"""Agente de consultas generales con TOOL CALLING (S09 · Tools & Agents).

Ciclo invocar -> ejecutar -> reinvocar:
  1 · Decide:   el modelo (llm.bind_tools) emite `tool_calls` (qué herramienta y con qué argumentos).
  2 · Ejecutas: el agente corre la herramienta y le devuelve el resultado como ToolMessage.
  3 · Redacta:  el modelo escribe la respuesta con el dato real.
Con corte de seguridad (`consultor.max_iteraciones` en policy.yaml) para que el ciclo no sea infinito.

Reglas del proyecto:
- Solo herramientas de LECTURA (tools.registry.HERRAMIENTAS_LECTURA). Ninguna escritura.
- Guardián de hechos: toda cifra de la respuesta debe venir de las herramientas o de la pregunta;
  si no, se descarta el texto del LLM y se redacta con el respaldo determinista.
- Si el backend no soporta herramientas, devuelve None y el supervisor usa la cadena RAG.
"""
from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from autoland import governance as gov
from autoland import llm as _llm
from autoland.config import policy
from autoland.llm import prompts
from autoland.textutil import norm
from autoland.tools import mcp_cliente
from autoland.tools.registry import HERRAMIENTAS_LECTURA

log = logging.getLogger(__name__)
CIERRE = "¿Te ayudo a reservar un vehículo o a solicitar un crédito vehicular?"
SALUDO = ("¡Hola! Soy el asistente de Autoland. Puedo ayudarte a reservar un vehículo (dime el modelo y la sede) "
          "o a solicitar un crédito vehicular. También respondo dudas sobre precios, stock, sedes y políticas.")
DESPEDIDA = "¡Con gusto! Si necesitas reservar un vehículo o solicitar un crédito vehicular, aquí estaré."

# Mensajes de pura cortesía: no piden ningún dato, así que no se consulta al LLM ni a las herramientas.
_CORTESIA = {"hola", "holi", "holis", "alo", "hey", "hi", "hello", "buenas", "buenos", "buen", "dia", "dias", "tardes",
             "noches", "que", "tal", "como", "estas", "esta", "saludos", "gracias", "muchas", "mil", "ok", "okay", "vale",
             "listo", "perfecto", "genial", "chau", "chao", "adios", "hasta", "luego", "pronto", "bye"}
_DESPEDIDA = {"gracias", "chau", "chao", "adios", "luego", "pronto", "bye"}
# Argumentos que el LLM no puede inventar: deben venir del mensaje del cliente.
_ARGS_DEL_CLIENTE = ("modelo", "sede", "segmento", "marca")


def cortesia(texto: str) -> str | None:
    """Respuesta determinista si el mensaje es solo un saludo, agradecimiento o despedida; si no, None."""
    palabras = re.findall(r"[a-z]+", norm(texto or ""))
    if not palabras or len(palabras) > 6 or not set(palabras) <= _CORTESIA:
        return None
    return DESPEDIDA if set(palabras) & _DESPEDIDA else SALUDO


def argumentos_respaldados(args: dict, pregunta: str) -> list[str]:
    """Guardián de argumentos: devuelve los argumentos que el cliente NO mencionó (vacío = la llamada es válida).

    Un modelo pequeño tiende a rellenar `modelo`/`sede` con valores de ejemplo (p. ej. «Corolla» en «Lima») ante una
    pregunta que no los trae; ejecutar esa llamada mostraría al cliente datos que no pidió."""
    q = norm(pregunta)
    return [k for k in _ARGS_DEL_CLIENTE if isinstance(args.get(k), str) and args[k].strip() and norm(args[k]) not in q]


def herramientas() -> list:
    """Herramientas de lectura: locales (@tool) o, con MCP_TOOLS=1, las de los servidores MCP."""
    if mcp_cliente.habilitado():
        try:
            return mcp_cliente.herramientas_lectura()
        except Exception as e:  # el MCP es opcional: si falla se usan las locales
            log.warning("MCP no disponible (%s); uso las herramientas locales", e)
    return list(HERRAMIENTAS_LECTURA)


def _ejecutar(herramienta, args: dict):
    try:
        return mcp_cliente.invocar(herramienta, args)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _cifras(texto: str) -> set[str]:
    return {re.sub(r"\D", "", c) for c in re.findall(r"\d[\d,\.]*", texto or "") if re.sub(r"\D", "", c)}


def respaldado(texto: str, resultados: list[dict], pregunta: str) -> bool:
    """Guardián de hechos: las cifras del texto deben aparecer en los resultados o en la pregunta."""
    fuente = re.sub(r"\D", "", json.dumps([r["salida"] for r in resultados], ensure_ascii=False, default=str)) + \
        re.sub(r"\D", "", pregunta)
    return all(c in fuente for c in _cifras(texto))


def redactar_respaldo(resultados: list[dict], pregunta: str) -> str:
    """Respuesta determinista a partir de los resultados de las herramientas."""
    partes = []
    for r in resultados:
        nombre, args, out = r["herramienta"], r["args"], r["salida"]
        if isinstance(out, dict) and "error" in out:
            continue
        if nombre == "crm_precio" and out:
            partes.append(f"El {out['modelo']} {out['condicion']} tiene un precio de lista de US$ {int(out['precio_usd']):,} "
                          f"(S/ {int(out['precio_pen']):,}).")
        elif nombre == "crm_disponibilidad":
            n = len(out or [])
            partes.append(f"En {args.get('sede')} hay {n} unidad{'es' if n != 1 else ''} del {args.get('modelo')} disponible{'s' if n != 1 else ''}."
                          if n else f"Por ahora no hay unidades del {args.get('modelo')} en {args.get('sede')}.")
        elif nombre == "crm_inventario":
            modelos = list(dict.fromkeys(f"{v['marca']} {v['modelo']}" for v in out or []))
            donde = f" en {args['sede']}" if args.get("sede") else ""
            partes.append(f"Tenemos disponibles{donde}: {', '.join(modelos[:6])}." if modelos else
                          f"Por ahora no tenemos vehículos disponibles{donde} con ese criterio.")
        elif nombre == "politicas_buscar" and out:
            q = {w for w in norm(pregunta).split() if len(w) > 3}
            lineas = [ln.strip("- ") for frag in out for ln in str(frag).splitlines() if ln.strip() and not ln.startswith("#")]
            if lineas:
                partes.append(max(lineas, key=lambda ln: sum(w[:5] in norm(ln) for w in q)))
    return " ".join(partes)


def responder(pregunta: str, thread_id: str = "-") -> dict | None:
    """Devuelve {texto, herramientas, backend} o None si el modelo no soporta tool calling."""
    tools = herramientas()
    por_nombre = {t.name: t for t in tools}
    try:
        llm = _llm.get_llm().bind_tools(tools)
    except NotImplementedError:
        return None
    msgs = [SystemMessage(prompts.CONSULTOR), HumanMessage(pregunta)]
    resultados: list[dict] = []
    texto = ""
    for _ in range(policy()["consultor"]["max_iteraciones"]):  # corte de seguridad
        try:
            ai = llm.invoke(msgs)
        except Exception as e:
            log.warning("LLM con herramientas no disponible: %s", e)
            break
        msgs.append(ai)
        if not ai.tool_calls:  # 3 · redacta
            texto = str(ai.content).strip()
            break
        for tc in ai.tool_calls:  # 1 · decide  ->  2 · ejecutas
            h = por_nombre.get(tc["name"])
            if inventados := argumentos_respaldados(tc["args"], pregunta):  # el LLM propone, las reglas validan
                gov.trazar(thread_id, "consulta", "consultor", "guardian_argumentos", tc["name"],
                           {"args": tc["args"], "inventados": inventados})
                salida = {"error": f"El cliente no mencionó {', '.join(inventados)}; no uses valores inventados."}
            else:
                salida = _ejecutar(h, tc["args"]) if h else {"error": f"herramienta desconocida: {tc['name']}"}
                resultados.append({"herramienta": tc["name"], "args": tc["args"], "salida": salida})
                gov.trazar(thread_id, "consulta", "consultor", "tool_calling", tc["name"], {"args": tc["args"]})
            msgs.append(ToolMessage(content=json.dumps(salida, ensure_ascii=False, default=str),
                                    tool_call_id=tc["id"], name=tc["name"]))
    if texto and not respaldado(texto, resultados, pregunta):
        gov.trazar(thread_id, "consulta", "consultor", "guardian_hechos", "texto_descartado", {})
        texto = ""
    if not texto and resultados:
        texto = redactar_respaldo(resultados, pregunta)
    if not texto:
        return None
    if CIERRE not in texto:
        texto = f"{texto}\n\n{CIERRE}"
    return {"texto": texto, "herramientas": [r["herramienta"] for r in resultados]}
