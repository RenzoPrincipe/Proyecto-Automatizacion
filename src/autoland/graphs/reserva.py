"""AG-01 · Atender la consulta de reserva (TO-BE agéntico). Un nodo por tarea del BPMN.

Esperas (cliente, jefe de ventas, asesor) = nodo `esperar` con LangGraph interrupt.
Temporizadores (12 h, 24 h, 4 h, 30 s) = reloj simulado con /avanzar en el chat.
"""
from __future__ import annotations

import concurrent.futures as cf
import contextvars
import re
import uuid
from typing import Literal

from langgraph.graph import START, StateGraph
from langgraph.types import Command, Send

from autoland import governance as gov
from autoland.agents import conversacional as conv
from autoland.agents.decision_agentes import FalloAgente, sugerir_alternativa
from autoland.agents.extraccion import (buscar_modelo, color_de, condicion_de, descuento_monto_de, extraer_consulta,
                                        monto)
from autoland.config import env, policy
from autoland.decision import decide_booleano, decide_texto
from autoland.decision.politica import descuento_requiere_jefe, puede, roles_de
from autoland.domain import TIPO_CAMBIO, sedes
from autoland.graphs import desvio
from autoland.graphs.state import A1, A3, A4, AG01, Entrada, Salida, esperar, m, nota, thread, volver
from autoland.graphs.state import EstadoReserva as Estado
from autoland.knowledge import buscar
from autoland.textutil import norm
from autoland.tools import crm, mensajeria

P = "reserva"
VIN = re.compile(r"\bAL\d{5}\b", re.I)


def _canal(st: Estado) -> str:
    return (st.get("consulta") or {}).get("canal") or st.get("canal") or "whatsapp"


def _a4(st: Estado, config, tipo: str, ctx: dict) -> dict:
    return conv.enviar(tipo, ctx, _canal(st), thread(config), A4)


def _vehiculo_txt(v: dict) -> str:
    return f"{v['marca']} {v['modelo']} {v['condicion']} {v['anio']} ({v['color']}, VIN {v['vin']})"


# ---------- 1-2. Formular y validar la consulta ----------
def r_extraer(st: Estado, config) -> Command[Literal["r_validar", "esperar", "__end__"]]:
    esp = st.get("espera") or {}
    seguir = esp.get("tipo") == "datos_reserva"
    texto = (st.get("evento") or {}).get("texto") if seguir else f"{st.get('previo', '')} {st.get('entrada', '')}".strip()
    nuevo = extraer_consulta(texto or "")
    previa = (st.get("consulta") or {}) if seguir else {}
    if seguir and (texto or "").strip():  # ¿responde a la espera, pregunta otra cosa o cancela?
        tipo = desvio.clasificar(texto, desvio.aporto(nuevo, previa, ("modelo", "sede", "descuento_pct", "correo", "color", "condicion", "descuento_monto")),
                                 completo=bool(previa.get("modelo")) and previa.get("sede") in sedes())
        if tipo:
            gov.trazar(thread(config), P, "r_extraer", AG01, "desvio", {"tipo": tipo})
        if tipo == "cancelar":
            return Command(update={"espera": {}, "evento": {}, "desenlace": "Consulta de reserva cancelada por el cliente",
                                   "mensajes": [m(A4, "Listo, dejé sin efecto tu consulta de reserva. ¿En qué más te ayudo?")]},
                           goto="__end__")
        if tipo == "pregunta":
            msgs = desvio.responder_pregunta(texto, thread(config), A4, "consulta de reserva", esp.get("faltantes", ""))
            return Command(update={"mensajes": msgs, "espera": esp, "evento": {}}, goto="esperar")
    consulta = {**previa, **{k: v for k, v in nuevo.items() if v not in (None, "")}}
    consulta.setdefault("canal", st.get("canal", "whatsapp"))
    consulta = mensajeria.con_correo(thread(config), consulta)  # el correo ya dado en la conversación sirve
    gov.trazar(thread(config), P, "r_extraer", AG01, "consulta_extraida", consulta)
    return Command(update={"consulta": consulta, "espera": {}, "evento": {}}, goto="r_validar")


def _opciones_en_sede(sede: str) -> str:
    """Modelos disponibles en una sede, agrupados (para que el cliente elija cuando no dijo el modelo)."""
    filas = [v for v in crm.inventario_disponible() if v["sede"] == sede]
    if not filas:
        return f"Por ahora no tenemos vehículos disponibles en {sede}; puedo buscarte uno en otra sede."
    grupos: dict[str, set] = {}
    for v in filas:
        grupos.setdefault(f"{v['marca']} {v['modelo']}", set()).add(v["condicion"])
    lista = "; ".join(f"{k} ({' y '.join(sorted(c))})" for k, c in sorted(grupos.items()))
    return f"En {sede} tenemos disponibles: {lista}. ¿Cuál te interesa?"


def r_validar(st: Estado, config) -> Command[Literal["esperar", "r_registrar", "__end__"]]:
    c = st["consulta"]
    pol = policy()["reserva"]
    if (c.get("cantidad") or 1) > 1:  # A9/C4: varias unidades o flota -> lo atiende un asesor
        crm.alerta("asesor", f"Pedido de {c['cantidad']} unidades ({c.get('modelo') or 'modelo por definir'}) en "
                             f"{c.get('sede') or 'sede por definir'}: atender como flota")
        gov.trazar(thread(config), P, "r_validar", AG01, "derivacion_flota", {"cantidad": c["cantidad"]})
        return Command(update={"mensajes": [m(A4, "Por este chat reservamos una unidad por consulta. Para varias unidades "
                                                  "(flota o empresa) te atiende un asesor comercial con condiciones "
                                                  "especiales; ya le avisé y te contactará pronto.")],
                               "desenlace": "Derivado a un asesor: varias unidades"}, goto="__end__")
    faltan = []
    if not c.get("modelo"):
        faltan.append("el modelo que te interesa")
    if not c.get("sede") or c["sede"] not in sedes():
        faltan.append(f"tu sede preferida ({', '.join(sedes())})")
    if mensajeria.correo_obligatorio() and not c.get("correo"):
        faltan.append("tu correo electrónico (para enviarte la propuesta)")
    d = c.get("descuento_pct")
    if d is not None and not (0 <= float(d) <= pol["descuento_max_pct"]):
        faltan.append(f"un descuento entre 0 % y {pol['descuento_max_pct']} %")
        c = {**c, "descuento_pct": None}
    dec = decide_booleano("contrato_valido", not faltan, evidencia={"faltantes": faltan})
    gov.registrar_decision(thread(config), dec)
    if faltan:
        msgs = [_a4(st, config, "datos_faltantes", {"tramite": "consulta de reserva", "faltantes": ", ".join(faltan)})]
        if not c.get("modelo") and c.get("sede") in sedes():  # A1: ofrece lo que hay en esa sede (dato del CRM)
            msgs.append(m(A1, _opciones_en_sede(c["sede"])))
        return Command(update={"consulta": c, "mensajes": msgs, "desenlace": "Consulta en espera de los datos del cliente",
                               "espera": {"tipo": "datos_reserva", "retorno": "r_extraer", "roles": ["cliente"],
                                          "descripcion": "datos faltantes del cliente",
                                          "faltantes": ", ".join(faltan)}}, goto="esperar")
    return Command(update={"consulta": {**c, "descuento_pct": float(c.get("descuento_pct") or 0)}, "desenlace": ""},
                   goto="r_registrar")


# ---------- 3. Registrar en el CRM ----------
def r_registrar(st: Estado, config) -> Command[Literal["r_orquestar"]]:
    cid = crm.registrar_consulta(thread(config), st["consulta"])
    gov.trazar(thread(config), P, "r_registrar", "mcp-crm", "consulta_registrada", {"id": cid})
    return Command(update={"reserva": {"cid": cid}}, goto="r_orquestar")


# ---------- 4. Orquestador: subagentes en paralelo ----------
def r_orquestar(st: Estado, config) -> Command[Literal["r_disp", "r_precio", "r_acuse", "__end__"]]:
    if env("ORQUESTADOR_FALLA", "0") == "1":
        crm.alerta("asesor", f"Fallo del orquestador AG-01 en {st['reserva']['cid']}")
        return Command(update={"mensajes": [nota("❌ Falló el orquestador AG-01. El asesor atenderá la consulta de forma manual."),
                                            m(A4, "Un asesor comercial continuará con tu consulta en breve. ¡Gracias por tu paciencia!")],
                               "desenlace": "Derivado a atención manual"}, goto="__end__")
    run = uuid.uuid4().hex[:8]
    c = st["consulta"]
    gov.trazar(thread(config), P, "r_orquestar", AG01, "subagentes_activados", {"sedes": sedes(), "run": run})
    envios = [Send("r_disp", {"run": run, "sede": s, "modelo": c["modelo"], "condicion": c.get("condicion")}) for s in sedes()]
    envios += [Send("r_precio", {"run": run, "modelo": c["modelo"]}),
               Send("r_acuse", {"run": run, "canal": _canal(st), "thread": thread(config)})]
    return Command(update={"run": run}, goto=envios)


def r_acuse(arg: dict) -> dict:
    return {"mensajes": [conv.enviar("acuse", {"tramite": "consulta de reserva"}, arg["canal"], arg["thread"], A4)]}


def r_disp(arg: dict) -> dict:
    """A1 · multi-instancia: una instancia por sede, con temporizador de frontera de 30 s."""
    def _consulta():
        if env("DISPONIBILIDAD_FALLA", "0") == "1":
            raise RuntimeError("timeout del inventario")
        return crm.disponibilidad(arg["modelo"], arg["sede"], arg.get("condicion"))

    with cf.ThreadPoolExecutor(1) as ex:
        try:
            vehiculos = ex.submit(contextvars.copy_context().run, _consulta).result(timeout=policy()["reserva"]["timeout_disponibilidad_s"])
            return {"disp": [{"run": arg["run"], "sede": arg["sede"], "vehiculos": vehiculos}]}
        except Exception as e:
            return {"disp": [{"run": arg["run"], "sede": arg["sede"], "error": str(e) or "30 s sin respuesta"}]}


def r_precio(arg: dict) -> dict:
    """A2 · RAG sobre la lista de precios (precio vigente por condición + política aplicable)."""
    nuevo, semi = crm.precio(arg["modelo"], "nuevo"), crm.precio(arg["modelo"], "seminuevo")
    politicas = [d.page_content for d in buscar(f"precio descuento reserva {arg['modelo']}")][:2]
    return {"precio_ref": {"run": arg["run"], "nuevo": nuevo, "seminuevo": semi, "politicas": politicas}}


# ---------- 5. ¿Hay disponibilidad? ----------
def r_consolidar(st: Estado, config) -> Command[Literal["esperar", "r_alternativa", "r_bloquear"]]:
    run, c = st["run"], st["consulta"]
    items = [d for d in st.get("disp", []) if d["run"] == run]
    errores = [d for d in items if "error" in d]
    gov.trazar(thread(config), P, "r_consolidar", A1, "disponibilidad",
               {"sedes": {d["sede"]: len(d.get("vehiculos", [])) for d in items}, "errores": len(errores)})
    if errores:
        return Command(update={
            "mensajes": [nota(f"⚠️ {A1} falló en {', '.join(d['sede'] for d in errores)} ({errores[0]['error']}). "
                              "Un asesor debe resolver la disponibilidad desde la bandeja del backoffice: escribe el VIN "
                              "disponible (ej. «disponible AL00012») o «sin stock».")],
            "espera": {"tipo": "hitl_disponibilidad", "retorno": "r_hitl_disp", "roles": roles_de("resolver_disponibilidad"),
                       "descripcion": "el asesor resuelve la disponibilidad"}}, goto="esperar")
    preferida = [v for d in items if d["sede"] == c["sede"] for v in d.get("vehiculos", [])]
    otras = [v for d in items if d["sede"] != c["sede"] for v in d.get("vehiculos", [])]
    color = c.get("color")
    con_color = [v for v in preferida + otras if color and v["color"] == color]   # A7: el color pedido primero
    v = (con_color or preferida or otras or [None])[0]
    if v is None:
        return Command(goto="r_alternativa")
    msgs = []
    if color and v["color"] != color:  # nunca se cambia el color en silencio
        msgs.append(m(A1, f"No tenemos el {v['modelo']} en {color} disponible; te propongo uno {v['color']}."))
    return Command(update={"reserva": {**st["reserva"], "vehiculo": v, "otra_sede": v["sede"] != c["sede"]},
                           "mensajes": msgs}, goto="r_bloquear")


def r_hitl_disp(st: Estado, config) -> Command[Literal["esperar", "r_bloquear", "r_alternativa"]]:
    ev = st.get("evento") or {}
    if not puede(ev.get("rol", "cliente"), "resolver_disponibilidad"):
        return Command(update={"mensajes": [nota("Esperando que el asesor resuelva la disponibilidad (bandeja del backoffice).")]},
                       goto="esperar")
    vin = VIN.search(ev.get("texto", ""))
    gov.trazar(thread(config), P, "r_hitl_disp", "asesor", "disponibilidad_manual", {"texto": ev.get("texto")})
    if vin and (v := crm.vehiculo(vin.group(0).upper())) and v["estado"] == "disponible":
        return Command(update={"reserva": {**st["reserva"], "vehiculo": v}, "espera": {},
                               "mensajes": [nota(f"✔ Asesor resolvió la disponibilidad: {vin.group(0).upper()}. El flujo vuelve al agente.")]},
                       goto="r_bloquear")
    return Command(update={"espera": {}, "mensajes": [nota("✔ Asesor indicó que no hay stock. Se busca alternativa.")]},
                   goto="r_alternativa")


# ---------- No hay stock: A3 sugiere alternativa ----------
def r_alternativa(st: Estado, config) -> Command[Literal["esperar", "r_bloquear", "__end__"]]:
    c = st["consulta"]
    try:
        dec, v, motivo = sugerir_alternativa(c["modelo"], c.get("condicion"))
    except FalloAgente as e:
        return Command(update={
            "mensajes": [nota(f"⚠️ {A3} falló ({e}). Asesor: propone la alternativa a mano escribiendo el VIN o «ninguna» (bandeja del backoffice).")],
            "espera": {"tipo": "hitl_alternativa", "retorno": "r_hitl_alt", "roles": roles_de("proponer_alternativa"),
                       "descripcion": "el asesor propone la alternativa"}}, goto="esperar")
    gov.registrar_decision(thread(config), dec)
    gov.trazar(thread(config), P, "r_alternativa", A3, "alternativa", {"vin": dec.opcion, "p": dec.p, "motivo": motivo})
    if v is None:
        msg = _a4(st, config, "sin_stock", {"modelo": c["modelo"]})
        return Command(update={"mensajes": [msg], "desenlace": "Consulta cerrada: sin stock ni alternativa"}, goto="__end__")
    nota_alt = f"No tenemos el {c['modelo']} disponible, pero te proponemos una alternativa equivalente por {motivo}. "
    return Command(update={"reserva": {**st["reserva"], "vehiculo": v, "alternativa": True, "nota_alternativa": nota_alt},
                           "mensajes": [nota(f"Alternativa elegida: {v['modelo']} {v['vin']} · p={dec.p:.2f} ({dec.backend})", A3)]},
                   goto="r_bloquear")


def r_hitl_alt(st: Estado, config) -> Command[Literal["esperar", "r_bloquear", "__end__"]]:
    ev = st.get("evento") or {}
    if not puede(ev.get("rol", "cliente"), "proponer_alternativa"):
        return Command(update={"mensajes": [nota("Esperando que el asesor proponga la alternativa (bandeja del backoffice).")]},
                       goto="esperar")
    vin = VIN.search(ev.get("texto", ""))
    if vin and (v := crm.vehiculo(vin.group(0).upper())) and v["estado"] == "disponible":
        nota_alt = f"No tenemos el {st['consulta']['modelo']} disponible; un asesor te propone esta alternativa. "
        return Command(update={"espera": {}, "reserva": {**st["reserva"], "vehiculo": v, "alternativa": True,
                                                          "nota_alternativa": nota_alt}}, goto="r_bloquear")
    msg = _a4(st, config, "sin_stock", {"modelo": st["consulta"]["modelo"]})
    return Command(update={"espera": {}, "mensajes": [msg], "desenlace": "Consulta cerrada: sin stock ni alternativa"},
                   goto="__end__")


# ---------- 6. Bloqueo atómico ----------
def r_bloquear(st: Estado, config) -> Command[Literal["r_descuento", "__end__"]]:
    v, cid = st["reserva"]["vehiculo"], st["reserva"]["cid"]
    ok = crm.bloquear(v["vin"], cid)
    gov.trazar(thread(config), P, "r_bloquear", "mcp-crm", "bloqueo", {"vin": v["vin"], "ok": ok})
    if not ok:
        crm.actualizar_consulta(cid, estado="cerrada_reservado_por_otro")
        msg = _a4(st, config, "reservado_por_otro", {"modelo": v["modelo"], "vin": v["vin"]})
        return Command(update={"mensajes": [msg], "desenlace": "Consulta cerrada: vehículo reservado por otro cliente"},
                       goto="__end__")
    crm.actualizar_consulta(cid, estado="bloqueo_provisional", vin=v["vin"])
    return Command(goto="r_descuento")


# ---------- 7. ¿Descuento sobre el umbral? (política determinista) ----------
def _pct_de_monto(dm: dict, v: dict) -> float:
    lista = crm.precio(v["modelo"], v["condicion"])["precio_usd"]
    usd = dm["monto"] if dm.get("moneda") == "USD" else dm["monto"] / TIPO_CAMBIO
    return round(usd / lista * 100, 1)


def r_descuento(st: Estado, config) -> Command[Literal["r_propuesta", "esperar"]]:
    c = st["consulta"]
    msgs: list[dict] = []
    if c.get("descuento_monto") and not c.get("descuento_pct"):  # A8: «1000 dólares de descuento»
        dm, pol = c["descuento_monto"], policy()["reserva"]
        pct = _pct_de_monto(dm, st["reserva"]["vehiculo"])
        simbolo = "US$" if dm.get("moneda") == "USD" else "S/"
        if pct > pol["descuento_max_pct"]:
            msgs.append(m(A4, f"Un descuento de {simbolo} {dm['monto']:,.0f} equivale al {pct:g} % y supera el máximo "
                              f"posible ({pol['descuento_max_pct']} %); te muestro el precio sin ese descuento."))
            pct = 0.0
        else:
            msgs.append(nota(f"Descuento de {simbolo} {dm['monto']:,.0f} = {pct:g} % del precio de lista."))
        c = {**c, "descuento_pct": pct}
    d = float(c.get("descuento_pct") or 0)
    if not descuento_requiere_jefe(d):
        return Command(update={"consulta": c, "mensajes": msgs,
                               "reserva": {**st["reserva"], "descuento_aplicado": d}}, goto="r_propuesta")
    if not descuento_requiere_jefe(d):
        return Command(update={"reserva": {**st["reserva"], "descuento_aplicado": d}}, goto="r_propuesta")
    umbral = policy()["reserva"]["umbral_descuento_pct"]
    gov.trazar(thread(config), P, "r_descuento", "politica", "descuento_fuera_de_umbral", {"pct": d, "umbral": umbral})
    return Command(update={
        "consulta": c,
        "mensajes": msgs + [m(A4, f"Estamos validando el descuento de {d:g} % con el jefe de ventas; te escribo apenas tenga la respuesta."),
                     nota(f"🔒 Descuento de {d:g} % supera el umbral de {umbral} %. Requiere autorización del jefe de ventas "
                          "(lo decide en la bandeja del backoffice: «apruebo» o «rechazo»). Recordatorio automático a las 4 h.")],
        "espera": {"tipo": "hitl_descuento", "retorno": "r_hitl_desc", "roles": roles_de("autorizar_descuento"),
                   "descripcion": f"autorización del descuento de {d:g} %", "horas": 0, "recordado": False}},
        goto="esperar")


def r_hitl_desc(st: Estado, config) -> Command[Literal["esperar", "r_propuesta"]]:
    ev, esp = st.get("evento") or {}, dict(st.get("espera") or {})
    if ev.get("horas"):
        esp["horas"] = esp.get("horas", 0) + ev["horas"]
        msgs = []
        if esp["horas"] >= policy()["reserva"]["recordatorio_jefe_h"] and not esp.get("recordado"):
            esp["recordado"] = True
            crm.alerta("jefe", "Recordatorio: aprobación de descuento pendiente")
            msgs.append(nota(f"⏰ {esp['horas']:g} h sin respuesta: se envió un recordatorio al jefe de ventas (chat)."))
        else:
            msgs.append(nota(f"⏱ Reloj: {esp['horas']:g} h esperando al jefe de ventas."))
        return Command(update={"espera": esp, "mensajes": msgs}, goto="esperar")
    if not puede(ev.get("rol", "cliente"), "autorizar_descuento"):
        return Command(update={"mensajes": [m(A4, "Tu descuento sigue en revisión con el jefe de ventas. Te aviso apenas responda.")]},
                       goto="esperar")
    dec = decide_texto("aprobacion_humana", ev.get("texto", ""))
    if dec.ruta != "auto":
        return Command(update={"mensajes": [nota("No entendí la decisión. Jefe de ventas: responde «apruebo» o «rechazo».")]},
                       goto="esperar")
    did = gov.registrar_decision(thread(config), dec)
    gov.registrar_feedback(did, "aprobacion_humana", dec.p, dec.opcion, dec.opcion, ev.get("rol"))
    d = float(st["consulta"]["descuento_pct"])
    aplicado = d if dec.opcion == "aprueba" else float(policy()["reserva"]["umbral_descuento_pct"])
    txt = "✔ Jefe de ventas autorizó el descuento especial." if dec.opcion == "aprueba" else \
        f"✖ Jefe de ventas rechazó el descuento especial; se aplica el máximo del sistema ({aplicado:g} %)."
    gov.trazar(thread(config), P, "r_hitl_desc", "jefe", "decision_descuento", {"decision": dec.opcion, "aplicado": aplicado})
    return Command(update={"espera": {}, "reserva": {**st["reserva"], "descuento_aplicado": aplicado,
                                                     "descuento_rechazado": dec.opcion != "aprueba"},
                           "mensajes": [nota(txt + " El flujo vuelve al agente.")]}, goto="r_propuesta")


# ---------- 8-9. Propuesta y espera de la respuesta del cliente ----------
def r_propuesta(st: Estado, config) -> Command[Literal["esperar"]]:
    r, c = st["reserva"], st["consulta"]
    v = r["vehiculo"]
    p = crm.precio(v["modelo"], v["condicion"])
    desc = float(r.get("descuento_aplicado") or 0)
    final = round(p["precio_usd"] * (1 - desc / 100))
    nota_desc = f", con {desc:g} % de descuento sobre US$ {int(p['precio_usd']):,}" if desc else ""
    if r.get("descuento_rechazado"):
        nota_desc += " (el descuento especial no fue autorizado)"
    if v["sede"] != c["sede"]:
        nota_desc += f"; el traslado desde {v['sede']} a {c['sede']} es sin costo"
    ctx = {"vehiculo": _vehiculo_txt(v), "sede": v["sede"], "precio_final": final,
           "precio_final_pen": round(final * TIPO_CAMBIO), "nota_descuento": nota_desc,
           "plazo_h": policy()["reserva"]["plazo_respuesta_h"], "nota_alternativa": r.get("nota_alternativa", "")}
    crm.actualizar_consulta(r["cid"], estado="propuesta_enviada", precio_final=final)
    msg = _a4(st, config, "propuesta_reserva", ctx)
    return Command(update={"reserva": {**r, "precio_final": final, "precio_lista": p["precio_usd"]}, "mensajes": [msg],
                           "espera": {"tipo": "respuesta_propuesta", "retorno": "r_respuesta", "roles": ["cliente"],
                                      "descripcion": "respuesta del cliente a la propuesta (24 h)", "horas": 0,
                                      "recordado": False}}, goto="esperar")


_PREGUNTA = re.compile(r"\?|^\W*(que|cual|cuales|cuanto|cuanta|como|donde|cuando|tiene|hay|incluye|puedo|se puede|"
                       r"me (das|dan|explicas)|y (si|la|el|los|las|cuanto|que))\b")
_CONFIRMA = re.compile(r"\b(confirm\w*|acepto|reservalo|reservala|lo quiero|la quiero|lo tomo|de acuerdo|dale|trato hecho)\b|"
                       r"^\W*(si|ok|listo|va|ya|perfecto)\b")
_RECHAZA = re.compile(r"^\W*no\b|\b(ya no|no gracias|no me interesa|no quiero|lo pienso|muy caro)\b")
_NEGOCIA = re.compile(r"mas barato|rebaja|descuento|me lo dejas|me la dejas|te doy|te ofrezco|ofrezco|lo dejas en|"
                      r"la dejas en|precio especial|mejor precio")


def tipo_respuesta(texto: str, v: dict) -> str:
    """Cómo responde el cliente a la propuesta: cambio · contraoferta · pregunta · respuesta (sí/no)."""
    t = norm(texto)
    otro_modelo = buscar_modelo(texto)
    otra_condicion = condicion_de(texto)
    if (otro_modelo and norm(otro_modelo) != norm(v["modelo"])) or (otra_condicion and otra_condicion != v["condicion"]):
        return "cambio"
    if _NEGOCIA.search(t):
        return "contraoferta"
    if _PREGUNTA.search(t) and not (_CONFIRMA.search(t) or _RECHAZA.search(t)):
        return "pregunta"
    return "respuesta"


def _cambiar_vehiculo(st: Estado, config, texto: str) -> Command:
    r, c = st["reserva"], st["consulta"]
    v = r["vehiculo"]
    crm.liberar(v["vin"])
    crm.actualizar_consulta(r["cid"], estado="liberada")
    gov.trazar(thread(config), P, "r_respuesta", "mcp-crm", "cambio_de_vehiculo", {"vin_liberado": v["vin"]})
    nuevo_modelo = buscar_modelo(texto) or c["modelo"]
    nueva = {**c, "modelo": nuevo_modelo, "condicion": condicion_de(texto) if nuevo_modelo == c["modelo"] else
             condicion_de(texto), "color": color_de(texto), "descuento_pct": c.get("descuento_pct"),
             "descuento_monto": None}
    return Command(update={"espera": {}, "evento": {}, "consulta": nueva, "mensajes": [m(
        A4, f"Listo, liberé el {v['marca']} {v['modelo']} {v['condicion']}. Busco ahora el {nuevo_modelo}"
            f"{' ' + nueva['condicion'] if nueva.get('condicion') else ''} para ti.")]}, goto="r_validar")


def _contraoferta(st: Estado, config, texto: str, esp: dict) -> Command:
    r, pol = st["reserva"], policy()["reserva"]
    t = norm(texto)
    lista = r.get("precio_lista") or crm.precio(r["vehiculo"]["modelo"], r["vehiculo"]["condicion"])["precio_usd"]
    pct = None
    if (mp := re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%", t)):
        pct = float(mp.group(1).replace(",", "."))
    elif (dm := descuento_monto_de(texto)):
        pct = _pct_de_monto(dm, r["vehiculo"])
    elif (mo := re.search(r"(\d[\d,\.]*\s*(?:mil|k)?)\s*(dolares|usd|us\$|soles|s/)?", t)) and monto(mo.group(1)):
        oferta = monto(mo.group(1))
        oferta_usd = oferta / TIPO_CAMBIO if (mo.group(2) or "") in {"soles", "s/"} else oferta
        pct = round((1 - oferta_usd / lista) * 100, 1)
    if pct is None:
        return Command(update={"espera": esp, "evento": {}, "mensajes": [m(
            A4, f"Puedo pedir un descuento: dime cuánto buscas (en % o el precio que te gustaría). Hasta "
                f"{pol['umbral_descuento_pct']} % lo aplico al momento; más, lo evalúa el jefe de ventas. "
                "La unidad sigue separada para ti.")]}, goto="esperar")
    if pct <= 0:
        return Command(update={"espera": esp, "evento": {}, "mensajes": [m(
            A4, "Ese monto ya cubre el precio de la propuesta. ¿La confirmas? Responde «confirmo» o «no».")]}, goto="esperar")
    if pct > pol["descuento_max_pct"]:
        return Command(update={"espera": esp, "evento": {}, "mensajes": [m(
            A4, f"Lo siento, ese precio equivale a un {pct:g} % de descuento y supera el máximo posible "
                f"({pol['descuento_max_pct']} %). La propuesta sigue en pie: responde «confirmo» o «no».")]}, goto="esperar")
    gov.trazar(thread(config), P, "r_respuesta", A4, "contraoferta", {"pct": pct})
    return Command(update={"espera": {}, "evento": {}, "consulta": {**st["consulta"], "descuento_pct": pct,
                                                                     "descuento_monto": None},
                           "mensajes": [nota(f"Contraoferta del cliente: {pct:g} % de descuento sobre US$ {int(lista):,}.")]},
                   goto="r_descuento")


def r_respuesta(st: Estado, config) -> Command[Literal["esperar", "r_confirmar", "r_liberar", "r_validar", "r_descuento"]]:
    ev, esp = st.get("evento") or {}, dict(st.get("espera") or {})
    pol = policy()["reserva"]
    if ev.get("horas"):
        esp["horas"] = esp.get("horas", 0) + ev["horas"]
        if esp["horas"] >= pol["plazo_respuesta_h"]:
            return Command(update={"espera": {}, "mensajes": [nota(f"⏰ Venció el plazo de {pol['plazo_respuesta_h']} h sin respuesta.")]},
                           goto="r_liberar")
        if esp["horas"] >= pol["recordatorio_cliente_h"] and not esp.get("recordado"):
            esp["recordado"] = True
            msg = _a4(st, config, "recordatorio", {"vehiculo": _vehiculo_txt(st["reserva"]["vehiculo"]),
                                                   "horas_restantes": round(pol["plazo_respuesta_h"] - esp["horas"])})
            return Command(update={"espera": esp, "mensajes": [msg]}, goto="esperar")
        return Command(update={"espera": esp, "mensajes": [nota(f"⏱ Reloj: {esp['horas']:g} h desde la propuesta.")]},
                       goto="esperar")
    if ev.get("rol", "cliente") != "cliente":
        return Command(update={"mensajes": [nota("La propuesta espera la respuesta del cliente (la responde el cliente).")]}, goto="esperar")
    texto = ev.get("texto", "")
    tipo = tipo_respuesta(texto, st["reserva"]["vehiculo"])
    gov.trazar(thread(config), P, "r_respuesta", A4, "respuesta_propuesta", {"tipo": tipo})
    if tipo == "cambio":            # A2: otro modelo o condición -> se libera esta unidad y se busca la nueva
        return _cambiar_vehiculo(st, config, texto)
    if tipo == "contraoferta":      # A3: es un pedido de descuento -> política y, si hace falta, el jefe
        return _contraoferta(st, config, texto, esp)
    if tipo == "pregunta":          # A1: una pregunta no confirma ni libera: la responde el asistente
        msgs = desvio.responder_pregunta(texto, thread(config), A4, "propuesta de reserva",
                                         "«confirmo» para reservarlo o «no» para liberarlo")
        return Command(update={"mensajes": msgs, "espera": esp, "evento": {}}, goto="esperar")
    dec = decide_texto("confirmacion", texto)
    gov.registrar_decision(thread(config), dec)
    if dec.ruta != "auto":
        return Command(update={"mensajes": [m(A4, "¿Confirmas la reserva? Respóndeme «sí, confirmo» o «no».")]}, goto="esperar")
    return Command(update={"espera": {}}, goto="r_confirmar" if dec.opcion == "si" else "r_liberar")


# ---------- 10. Desenlaces ----------
def r_confirmar(st: Estado, config) -> Command[Literal["__end__"]]:
    r = st["reserva"]
    v = r["vehiculo"]
    crm.actualizar_consulta(r["cid"], estado="confirmada")
    crm.marcar_reservado(v["vin"])
    msg = _a4(st, config, "constancia_reserva", {"codigo": r["cid"], "vehiculo": _vehiculo_txt(v), "sede": v["sede"],
                                                  "precio_final": r["precio_final"]})
    gov.trazar(thread(config), P, "r_confirmar", "trazabilidad", "evidencia_reserva",
               {"cid": r["cid"], "vin": v["vin"], "precio_final": r["precio_final"], "descuento": r.get("descuento_aplicado")})
    # Hechos para el supervisor (sin datos personales): si el cliente también pidió crédito, AG-02 financia ESTE vehículo
    resultado = {"codigo_reserva": r["cid"], "vin": v["vin"], "modelo": v["modelo"], "condicion": v["condicion"],
                 "sede": v["sede"], "precio_final_usd": r["precio_final"],
                 "precio_final_pen": round(r["precio_final"] * TIPO_CAMBIO)}
    return Command(update={"mensajes": [msg], "desenlace": "Reserva confirmada", "resultado": resultado}, goto="__end__")


def r_liberar(st: Estado, config) -> Command[Literal["__end__"]]:
    r = st["reserva"]
    crm.liberar(r["vehiculo"]["vin"])
    crm.actualizar_consulta(r["cid"], estado="liberada")
    msg = _a4(st, config, "reserva_cerrada", {"vehiculo": _vehiculo_txt(r["vehiculo"])})
    gov.trazar(thread(config), P, "r_liberar", "mcp-crm", "bloqueo_liberado", {"vin": r["vehiculo"]["vin"]})
    return Command(update={"mensajes": [msg], "desenlace": "Consulta cerrada: reserva liberada"}, goto="__end__")


NODOS = {f.__name__: f for f in [r_extraer, r_validar, r_registrar, r_orquestar, r_acuse, r_disp, r_precio, r_consolidar,
                                 r_hitl_disp, r_alternativa, r_hitl_alt, r_bloquear, r_descuento, r_hitl_desc,
                                 r_propuesta, r_respuesta, r_confirmar, r_liberar]}
# Nodos alcanzados con Send (multi-instancia) que convergen en r_consolidar
FAN_IN = ("r_consolidar", ["r_disp", "r_precio", "r_acuse"])
# Nodos a los que puede volver `esperar` (espera.retorno): declarados para que LangGraph dibuje esas aristas
RETORNOS = ["r_extraer", "r_hitl_disp", "r_hitl_alt", "r_hitl_desc", "r_respuesta", "__end__"]


def subgrafo():
    """AG-01 como subgrafo con estado privado (aislamiento de contexto). Hereda el checkpointer del supervisor."""
    g = StateGraph(Estado, input_schema=Entrada, output_schema=Salida)
    for nombre, fn in NODOS.items():
        g.add_node(nombre, fn)
    g.add_node("esperar", esperar)
    g.add_edge(START, "r_extraer")
    destino, origenes = FAN_IN
    for o in origenes:
        g.add_edge(o, destino)
    g.add_conditional_edges("esperar", volver, RETORNOS)
    return g.compile(name="ag01_reservas")
