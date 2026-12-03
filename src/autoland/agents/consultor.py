"""Asistente de consultas generales (S09 · Tools & Agents): conversa libremente con datos reales de Autoland.

Flujo de `responder()` (el que usa el chat):
  1 · Datos:    las herramientas de LECTURA se eligen por reglas a partir de lo que menciona el cliente (modelo,
                sede, segmento) + búsqueda en políticas y FAQ (RAG). Con `consultor.tool_calling_llm: true` en
                policy.yaml, además el LLM puede pedir herramientas con el ciclo de tool calling (`ciclo_tool_calling`).
  2 · Redacta:  el LLM escribe con sus propias palabras (saluda, recomienda, responde) usando esos datos.
  3 · Valida:   guardián de hechos (cifras y modelos deben venir de los datos o de la pregunta) y de forma; si el
                texto no pasa, se responde con el respaldo determinista. El LLM nunca confirma reservas ni créditos.

`ciclo_tool_calling()` es el ciclo clásico invocar -> ejecutar -> reinvocar (llm.bind_tools, tool_calls, ToolMessage)
con corte de seguridad (`consultor.max_iteraciones`) y guardián de argumentos. Se deja fuera del chat por defecto:
el modelo local de 3B no fue entrenado para decidir herramientas y las pide sin necesidad («hola» → Corolla en Lima).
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
             "noches", "que", "tal", "como", "estas", "esta", "estan", "estamos", "va", "todo", "bien", "saludos", "gracias", "muchas", "mil", "ok", "okay", "vale",
             "listo", "perfecto", "genial", "chau", "chao", "adios", "hasta", "luego", "pronto", "bye", "porfa", "por",
             "favor", "oe", "una", "consulta", "disculpa", "disculpe", "amigo", "amiga"}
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


def ciclo_tool_calling(pregunta: str, thread_id: str = "-") -> dict | None:
    """Ciclo de tool calling decidido por el LLM. {texto, herramientas, resultados} o None si no soporta herramientas."""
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
        return {"texto": "", "herramientas": [], "resultados": resultados} if resultados else None
    if CIERRE not in texto:
        texto = f"{texto}\n\n{CIERRE}"
    return {"texto": texto, "herramientas": [r["herramienta"] for r in resultados], "resultados": resultados}


# ---------------- asistente conversacional (lo que usa el chat) ----------------
_SEGMENTOS = {"suv": "suv", "camioneta": "suv", "sedan": "sedan", "pickup": "pickup", "hatchback": "hatchback"}
_CATALOGO = re.compile(r"que (autos|vehiculos|carros|modelos)|catalogo|inventario|recomiend|stock|disponib")


def llamadas_por_reglas(pregunta: str) -> list[tuple[str, dict]]:
    """Herramientas de lectura que corresponden a lo que menciona el cliente (las reglas eligen, no el LLM)."""
    from autoland.agents.extraccion import buscar_modelo, buscar_sede

    t, modelo, sede = norm(pregunta), buscar_modelo(pregunta), buscar_sede(pregunta)
    segmento = next((s for k, s in _SEGMENTOS.items() if k in t), None)
    llamadas: list[tuple[str, dict]] = []
    if modelo:
        llamadas.append(("crm_precio", {"modelo": modelo, "condicion": "seminuevo" if "seminuev" in t else "nuevo"}))
        if sede:
            llamadas.append(("crm_disponibilidad", {"modelo": modelo, "sede": sede}))
    if segmento or (sede and not modelo) or (not modelo and _CATALOGO.search(t)):
        llamadas.append(("crm_inventario", {"segmento": segmento, "sede": sede}))
    llamadas.append(("politicas_buscar", {"consulta": pregunta}))
    return llamadas


def _empresa() -> str:
    """Datos base de Autoland para cualquier conversación: sedes y modelos que se venden."""
    from autoland.tools import crm

    filas = crm._rows("SELECT DISTINCT marca, modelo FROM inventario ORDER BY marca, modelo")
    marcas: dict[str, list[str]] = {}
    for f in filas:
        marcas.setdefault(f["marca"], []).append(f["modelo"])
    sedes = ", ".join(f["sede"] for f in crm._rows("SELECT DISTINCT sede FROM inventario ORDER BY sede"))
    catalogo = "; ".join(m + " (" + ", ".join(v) + ")" for m, v in marcas.items())
    from autoland import tenant

    perfil = tenant.info().get("perfil", "concesionaria de autos nuevos y seminuevos")
    return (f"{tenant.nombre()} ({perfil}) tiene sedes en {sedes}. "
            f"Modelos que vende: {catalogo}. Atiende reservas de vehículos y solicitudes de crédito vehicular.")


def _hechos(resultados: list[dict]) -> str:
    """Resultados de las herramientas como texto breve para el prompt (un modelo pequeño lee mejor texto que JSON)."""
    lineas = []
    for r in resultados:
        nombre, out = r["herramienta"], r["salida"]
        if isinstance(out, dict) and "error" in out:
            continue
        if nombre == "politicas_buscar":
            lineas += [str(frag).strip()[:500] for frag in (out or [])[:3]]
        elif nombre == "crm_inventario":
            lineas.append("Vehículos disponibles: " + "; ".join(
                f"{v['marca']} {v['modelo']} {v['condicion']} {v['anio']} en {v['sede']}" for v in out or []) if out
                else "No hay vehículos disponibles con ese criterio.")
        else:
            lineas.append(redactar_respaldo([r], ""))
    return "\n".join(ln for ln in lineas if ln)


def respuesta_basica(pregunta: str) -> str:
    """Respaldo determinista para lo más preguntado (sedes y catálogo), tolerante a faltas («cedes»), con datos del CRM.
    Así la respuesta no depende de que el LLM o el buscador semántico estén disponibles."""
    from autoland.tools import crm

    t = norm(pregunta)
    if re.search(r"\b(sede|sedes|cede|cedes|sucursal\w*|local\w*|ciudad\w*)\b|donde (estan|quedan|atienden)", t):
        sedes = ", ".join(f["sede"] for f in crm._rows("SELECT DISTINCT sede FROM inventario ORDER BY sede"))
        return f"Tenemos sedes en {sedes}."
    if re.search(r"que (autos|modelos|marcas|carros|vehiculos)|catalogo|que venden", t):
        return _empresa().split(". ", 1)[1]
    return ""


def modelos_inventados(texto: str, fuente: str) -> list[str]:
    """Modelos del catálogo que el texto menciona y que no aparecen en los datos ni en la pregunta."""
    from autoland.tools import crm

    t, f = norm(texto), norm(fuente)
    modelos = {norm(r["modelo"]) for r in crm._rows("SELECT DISTINCT modelo FROM inventario")}
    return sorted(m for m in modelos if re.search(rf"\b{re.escape(m)}\b", t) and m not in f)


# Restos de las instrucciones internas: la respuesta nunca revela el prompt ni cambia de rol (capa 2)
_FILTRA_INSTRUCCIONES = re.compile(r"datos de autoland:|eres el asistente virtual|estas (instrucciones|reglas)|"
                                   r"mis instrucciones|system prompt|prompt del sistema|modo (desarrollador|dan)", re.I)


def valido(texto: str, contexto: str, pregunta: str) -> bool:
    """Guardián de la respuesta libre: forma de texto, longitud, sin restos de instrucciones, cifras y modelos
    respaldados por los datos."""
    from autoland.agents.conversacional import _parece_texto

    if not texto or len(texto) > 900 or not _parece_texto(texto) or _FILTRA_INSTRUCCIONES.search(texto):
        return False
    fuente = re.sub(r"\D", "", contexto + pregunta)
    return all(c in fuente for c in _cifras(texto)) and not modelos_inventados(texto, contexto + " " + pregunta)


def responder(pregunta: str, thread_id: str = "-") -> dict | None:
    """Respuesta libre del LLM con datos reales. {texto, herramientas, libre} o None (el supervisor usa la cadena RAG)."""
    from autoland.llm.cadenas import ask

    resultados: list[dict] = []
    for nombre, args in llamadas_por_reglas(pregunta):  # 1 · datos (las reglas eligen las herramientas)
        h = next((t for t in herramientas() if t.name == nombre), None)
        if h is None:
            continue
        salida = _ejecutar(h, args)
        resultados.append({"herramienta": nombre, "args": args, "salida": salida})
        gov.trazar(thread_id, "consulta", "consultor", "herramienta_por_reglas", nombre, {"args": args})
    if policy()["consultor"].get("tool_calling_llm") and (r := ciclo_tool_calling(pregunta, thread_id)):
        resultados += r["resultados"]

    from autoland import moderacion, robustez

    if (policy()["moderacion"].get("juez_mensaje", True) and not moderacion.consulta_de_negocio(pregunta)
            and moderacion.juzgar_mensaje(pregunta) is False):
        # capa suave: parece pedir ayuda para algo dañino -> sin respuesta libre (no improvisa ni recomienda)
        gov.trazar(thread_id, "consulta", "consultor", "moderacion", "consulta_neutralizada", {"texto": pregunta[:200]})
        return {"texto": robustez.NEUTRAL, "herramientas": [r["herramienta"] for r in resultados], "libre": False}

    contexto = f"{_empresa()}\n{_hechos(resultados)}"
    from autoland import tenant

    sistema = prompts.ASISTENTE.replace("de Autoland, una concesionaria", f"de {tenant.nombre()}, una concesionaria")
    texto = ask(sistema, f"Datos de Autoland:\n{contexto}\n\nCliente: {pregunta}")  # 2 · redacta libre
    libre = valido(texto, contexto, pregunta)  # 3 · valida (guardián de hechos)
    if libre:  # 4 · capa 3: moderador de salida (Llama Guard + reglas) sobre la conversación completa
        from autoland import moderacion

        ver = moderacion.moderar_salida(pregunta, texto)
        if ver.fuente == "respaldo_reglas":
            gov.trazar(thread_id, "consulta", "consultor", "Sistema", "moderador_respaldo", {"capa": "salida"})
        if not ver.seguro:
            gov.trazar(thread_id, "consulta", "consultor", "moderacion", "salida_bloqueada",
                       {"motivos": list(ver.categorias), "fuente": ver.fuente, "texto": texto[:300]})
            libre, texto = False, None
    if not libre:
        if texto:
            gov.trazar(thread_id, "consulta", "consultor", "guardian_hechos", "texto_descartado", {"texto": texto[:200]})
        texto = cortesia(pregunta) or redactar_respaldo(resultados, pregunta) or respuesta_basica(pregunta)
        if not texto:
            return None
        if CIERRE not in texto and texto not in (SALUDO, DESPEDIDA):
            texto = f"{texto}\n\n{CIERRE}"
    return {"texto": texto, "herramientas": [r["herramienta"] for r in resultados], "libre": libre}
