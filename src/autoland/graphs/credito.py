"""AG-02 · Gestionar el expediente de crédito vehicular (TO-BE agéntico). Un nodo por tarea del BPMN.

Temporizadores: 3 min por documento (A5), 3 días por documento adicional, 10 días por la entidad.
"""
from __future__ import annotations

import concurrent.futures as cf
import contextvars
import re
import time
import uuid
from typing import Literal

from langgraph.graph import START, StateGraph
from langgraph.types import Command, Send

from autoland import governance as gov
from autoland.agents import conversacional as conv
from autoland.agents.decision_agentes import FalloAgente, elegir_entidad
from autoland.agents.extraccion import extraer_documento, extraer_solicitud, monto
from autoland.config import env, policy, settings
from autoland.domain import TIPO_CAMBIO, sedes
from autoland.decision import decide_booleano, decide_texto
from autoland.decision.politica import puede, roles_de
from autoland.graphs import desvio
from autoland.graphs.state import A5, A6, A7, A8, AG02, Entrada, Salida, esperar, m, nota, thread, volver
from autoland.graphs.state import EstadoCredito as Estado
from autoland.textutil import norm
from autoland.tools import crm, documentos, entidades, mensajeria

P = "credito"


def _canal(st: Estado) -> str:
    return st.get("canal") or "whatsapp"


def _a8(st: Estado, config, tipo: str, ctx: dict) -> dict:
    return conv.enviar(tipo, ctx, _canal(st), thread(config), A8, alertar_a="analista")


# ---------- 1-2. Solicitud y contrato ----------
def c_extraer(st: Estado, config) -> Command[Literal["c_validar", "esperar", "__end__"]]:
    esp = st.get("espera") or {}
    seguir = esp.get("tipo") == "datos_credito"
    texto = (st.get("evento") or {}).get("texto") if seguir else f"{st.get('previo', '')} {st.get('entrada', '')}".strip()
    nuevo = extraer_solicitud(texto or "")
    previa = (st.get("solicitud") or {}) if seguir else {}
    if seguir and (texto or "").strip():  # ¿responde a la espera, pregunta otra cosa o cancela?
        claves = ("nombre", "dni", "ingreso_mensual", "modelo", "cuota_inicial", "plazo_meses", "documentos", "correo",
                  "sede", "condicion")
        tipo = desvio.clasificar(texto, desvio.aporto(nuevo, previa, claves), completo=not faltantes(previa))
        if tipo:
            gov.trazar(thread(config), P, "c_extraer", AG02, "desvio", {"tipo": tipo})
        if tipo == "cancelar":
            return Command(update={"espera": {}, "evento": {}, "desenlace": "Solicitud de crédito cancelada por el cliente",
                                   "mensajes": [m(A8, "Listo, dejé sin efecto tu solicitud de crédito. ¿En qué más te ayudo?")]},
                           goto="__end__")
        if tipo == "pregunta":
            msgs = desvio.responder_pregunta(texto, thread(config), A8, "solicitud de crédito", esp.get("faltantes", ""))
            return Command(update={"mensajes": msgs, "espera": esp, "evento": {}}, goto="esperar")
    s = {**previa, **{k: v for k, v in nuevo.items() if v not in (None, "", [])}}
    s["documentos"] = list(dict.fromkeys((previa.get("documentos") or []) + (nuevo.get("documentos") or [])))
    s = mensajeria.con_correo(thread(config), s)
    s = _completar_vehiculo(s, {**(st.get("contexto") or {}), "thread_id": thread(config)})
    gov.trazar(thread(config), P, "c_extraer", AG02, "solicitud_extraida", s)
    return Command(update={"solicitud": s, "espera": {}, "evento": {}}, goto="c_validar")


def _completar_vehiculo(s: dict, ctx: dict) -> dict:
    """CRE-01: si financia el vehículo que acaba de reservar, sede y condición son las de esa unidad; si el modelo solo
    existe en una condición, no se pregunta."""
    if ctx.get("vin") and (v := crm.vehiculo(ctx["vin"])):
        return {**s, "modelo": s.get("modelo") or v["modelo"], "sede": v["sede"], "condicion": v["condicion"]}
    reserva = crm.reserva_confirmada(ctx.get("thread_id", "")) if ctx.get("thread_id") else None
    if reserva and (not s.get("modelo") or norm(s["modelo"]) == norm(reserva["modelo"])):
        # A12: financia la unidad que el cliente reservó en esta conversación, al precio acordado
        v = crm.vehiculo(reserva["vin"])
        return {**s, "modelo": v["modelo"], "sede": v["sede"], "condicion": v["condicion"], "vin_reservado": v["vin"],
                "codigo_reserva": reserva["id"], "precio_reservado_pen": round(float(reserva["precio_final"]) * TIPO_CAMBIO)}
    if s.get("modelo") and not s.get("condicion"):
        conds = crm.condiciones_disponibles(s["modelo"])
        if len(conds) == 1:
            s = {**s, "condicion": conds[0]}
    return s


def _precio_pen(s: dict) -> float | None:
    if s.get("precio_reservado_pen"):
        return float(s["precio_reservado_pen"])
    if s.get("modelo") and s.get("condicion") and (pr := crm.precio(s["modelo"], s["condicion"])):
        return float(pr["precio_pen"])
    return None


def _inicial_invalida(s: dict) -> str | None:
    """Texto del dato a corregir si la inicial no cumple (≥ inicial_min_pct del precio y < precio); None si cumple."""
    precio = _precio_pen(s)
    ini, pct = float(s["cuota_inicial"]), policy()["credito"]["inicial_min_pct"]
    if precio is None:  # aún sin condición: si supera el precio de TODAS, ya es inválida
        precios = [float(pr["precio_pen"]) for c in crm.condiciones_disponibles(s.get("modelo") or "")
                   if (pr := crm.precio(s["modelo"], c))]
        if precios and ini >= max(precios):
            return (f"una cuota inicial menor que el precio del vehículo (hasta S/ {max(precios):,.0f}); si pagas al "
                    "contado no necesitas crédito")
        return None
    if ini >= precio:
        return f"una cuota inicial menor que el precio del vehículo (S/ {precio:,.0f}); si pagas al contado no necesitas crédito"
    if ini < precio * pct / 100:
        return f"una cuota inicial de al menos S/ {precio * pct / 100:,.0f} ({pct:g} % del precio de S/ {precio:,.0f})"
    return None


def precios_del_modelo(modelo: str, condicion: str | None = None) -> str:
    """CRE-11: precio de lista del CRM (nunca del LLM) para que el cliente decida su cuota inicial."""
    conds = [condicion] if condicion else crm.condiciones_disponibles(modelo)
    partes = []
    for c in conds:
        pr = crm.precio(modelo, c)
        if pr:
            partes.append(f"{c} US$ {int(pr['precio_usd']):,} (S/ {int(pr['precio_pen']):,})")
    if not partes:
        return ""
    disponibles = crm.condiciones_disponibles(modelo)
    solo = f" Por ahora solo lo tenemos {disponibles[0]}." if len(disponibles) == 1 else ""
    return f"Precio de lista del {modelo}: {' · '.join(partes)}.{solo} La cuota inicial se descuenta de ese precio."


def faltantes(s: dict) -> list[str]:
    """Datos que le faltan a la solicitud para el contrato del BPMN (vacío = completa)."""
    pol = policy()["credito"]
    faltan = []
    if not s.get("nombre"):
        faltan.append("tu nombre completo")
    if not re.fullmatch(r"\d{8,9}", str(s.get("dni") or "")):
        faltan.append("tu DNI (8 dígitos) o carné de extranjería (9 dígitos)")
    if not s.get("ingreso_mensual") or float(s["ingreso_mensual"]) <= 0:
        faltan.append("tu ingreso mensual en soles")
    if not s.get("modelo"):
        faltan.append("el modelo del vehículo")
    elif not s.get("condicion") and len(crm.condiciones_disponibles(s["modelo"])) > 1:
        faltan.append("si lo quieres nuevo o seminuevo")
    if s.get("sede") not in sedes():
        faltan.append(f"tu sede preferida ({', '.join(sedes())})")
    if s.get("cuota_inicial") is None:
        faltan.append("la cuota inicial en soles")
    elif (minimo := _inicial_invalida(s)):  # A4/A5: la inicial debe ser menor que el precio y al menos el mínimo
        faltan.append(minimo)
    if s.get("plazo_meses") not in pol["plazos_meses_validos"]:
        faltan.append(f"el plazo en meses ({', '.join(map(str, pol['plazos_meses_validos']))})")
    if mensajeria.correo_obligatorio() and not s.get("correo"):
        faltan.append("tu correo electrónico (para avisarte la respuesta)")
    if not s.get("documentos"):
        faltan.append("tus documentos: DNI o carné de extranjería y un sustento de ingresos (boleta de pago; si eres "
                      "independiente, recibos por honorarios o tu declaración anual), súbelos con el clip 📎")
    return faltan


def c_validar(st: Estado, config) -> Command[Literal["esperar", "c_idempotencia"]]:
    faltan = faltantes(st["solicitud"])
    dec = decide_booleano("contrato_valido", not faltan, evidencia={"faltantes": faltan})
    gov.registrar_decision(thread(config), dec)
    if faltan:
        msg = _a8(st, config, "datos_faltantes", {"tramite": "solicitud de crédito", "faltantes": ", ".join(faltan)})
        msgs = [msg]
        s = st["solicitud"]
        if s.get("modelo") and (s.get("cuota_inicial") is None or not s.get("condicion")):
            if precio := precios_del_modelo(s["modelo"], s.get("condicion")):  # CRE-11: el precio antes de la inicial
                msgs.append(m(A8, precio))
        return Command(update={"mensajes": msgs, "desenlace": "Solicitud en espera de los datos del cliente",
                               "espera": {"tipo": "datos_credito", "retorno": "c_extraer", "roles": ["cliente"],
                                          "descripcion": "datos faltantes de la solicitud",
                                          "faltantes": ", ".join(faltan)}}, goto="esperar")
    return Command(update={"desenlace": ""}, goto="c_idempotencia")


# ---------- 3. Idempotencia ----------
def c_idempotencia(st: Estado, config) -> Command[Literal["c_vehiculo", "__end__"]]:
    s = st["solicitud"]
    clave = gov.clave_idempotencia(s["dni"], s["modelo"], s["cuota_inicial"], s["plazo_meses"])
    existente = crm.buscar_expediente(clave)
    gov.trazar(thread(config), P, "c_idempotencia", "reglas", "clave", {"clave": clave, "duplicado": bool(existente)})
    if existente:
        msg = _a8(st, config, "expediente_duplicado", {"codigo": existente["id"], "estado": existente["estado"]})
        return Command(update={"mensajes": [msg], "desenlace": "Duplicado detectado: sin cambios"}, goto="__end__")
    return Command(update={"solicitud": {**s, "clave": clave}}, goto="c_vehiculo")


# ---------- 4. Vehículo en inventario ----------
def c_vehiculo(st: Estado, config) -> Command[Literal["c_registrar", "__end__"]]:
    s = st["solicitud"]
    ctx = st.get("contexto") or {}
    # Multi-intención: si AG-01 acaba de reservar un vehículo para este cliente, se financia ESE vehículo
    # (ya está reservado, por eso no se busca entre los disponibles) al precio final acordado.
    aviso: list[dict] = []
    if not ctx.get("vin") and s.get("vin_reservado"):  # A12: la reserva confirmada en esta conversación
        ctx = {**ctx, "vin": s["vin_reservado"], "precio_final_pen": s["precio_reservado_pen"]}
        aviso.append(m(A8, f"Financiamos el {s['modelo']} que reservaste ({s['codigo_reserva']}) al precio acordado "
                           f"de S/ {s['precio_reservado_pen']:,.0f}."))
    reservado = crm.vehiculo(ctx["vin"]) if ctx.get("vin") else None
    if reservado is not None and reservado["estado"] == "reservado":
        v, precio_pen = reservado, float(ctx.get("precio_final_pen") or crm.precio(reservado["modelo"], reservado["condicion"])["precio_pen"])
        s = {**s, "modelo": v["modelo"]}
        gov.trazar(thread(config), P, "c_vehiculo", AG02, "vehiculo_de_la_reserva", {"vin": v["vin"]})
    else:
        v = crm.vehiculo_disponible(s["modelo"], s.get("sede"), s.get("condicion"))
        if v is None:
            msg = _a8(st, config, "vehiculo_no_disponible", {"modelo": s["modelo"]})
            return Command(update={"mensajes": [msg], "desenlace": "Solicitud cerrada: vehículo no disponible"}, goto="__end__")
        precio_pen = float(crm.precio(v["modelo"], v["condicion"])["precio_pen"])
        if s.get("sede") and v["sede"] != s["sede"]:  # CRE-12: nunca se asigna otra sede en silencio
            aviso.append(m(A8, f"En {s['sede']} no tenemos el {v['modelo']} {v['condicion']} disponible; la unidad "
                               f"está en {v['sede']} ({v['color']}, {v['anio']}). Seguimos con esa; si prefieres "
                               "esperar una unidad en tu sede, escribe «cancelar»."))
    monto_fin = max(precio_pen - float(s["cuota_inicial"]), 0)
    return Command(update={"solicitud": {**s, "vin": v["vin"], "precio_pen": precio_pen, "monto_financiar": monto_fin,
                                         "sede_unidad": v["sede"]}, "mensajes": aviso}, goto="c_registrar")


# ---------- 5. Registrar expediente ----------
def c_registrar(st: Estado, config) -> Command[Literal["c_orquestar"]]:
    s = st["solicitud"]
    eid = crm.registrar_expediente(s["clave"], thread(config), s)
    exp = {"id": eid, **s, "documentos_validados": {}}
    gov.trazar(thread(config), P, "c_registrar", "mcp-crm", "expediente_registrado", {"id": eid, "estado": "procesando"})
    return Command(update={"expediente": exp}, goto="c_orquestar")


# ---------- 6. Orquestador: acuse + extracción por documento en paralelo ----------
def c_orquestar(st: Estado, config) -> Command[Literal["c_doc", "c_acuse", "__end__"]]:
    exp = st["expediente"]
    if env("ORQUESTADOR_FALLA", "0") == "1":
        crm.alerta("analista", f"Fallo del orquestador AG-02 en {exp['id']}")
        return Command(update={"mensajes": [nota("❌ Falló el orquestador AG-02. El analista gestionará el expediente de forma manual."),
                                            m(A8, "Un analista de créditos continuará con tu solicitud en breve.")],
                               "desenlace": "Derivado a gestión manual"}, goto="__end__")
    run = uuid.uuid4().hex[:8]
    envios = [Send("c_doc", {"run": run, "nombre": d, "thread": thread(config)}) for d in exp["documentos"]]
    envios.append(Send("c_acuse", {"run": run, "canal": _canal(st), "thread": thread(config), "nombre": exp.get("nombre")}))
    gov.trazar(thread(config), P, "c_orquestar", AG02, "subagentes_activados", {"documentos": exp["documentos"], "run": run})
    return Command(update={"run": run}, goto=envios)


def c_acuse(arg: dict) -> dict:
    return {"mensajes": [conv.enviar("acuse", {"tramite": "solicitud de crédito", "nombre": arg.get("nombre")},
                                     arg["canal"], arg["thread"], A8, alertar_a="analista")]}


def _extraer(nombre: str, thread_id: str | None = None) -> dict:
    if env("EXTRACCION_FALLA", "0") == "1":
        raise RuntimeError("OCR no disponible")
    campos = extraer_documento(documentos.leer(nombre, thread_id))
    faltan = documentos.validar_esquema(campos)
    if campos.get("tipo") == "desconocido" or faltan:
        raise ValueError(f"esquema inválido (faltan: {', '.join(faltan) or 'tipo de documento'})")
    return campos


def c_doc(arg: dict) -> dict:
    """A5 · multi-instancia: una instancia por documento, con temporizador de frontera de 3 min."""
    with cf.ThreadPoolExecutor(1) as ex:
        try:
            campos = ex.submit(contextvars.copy_context().run, _extraer, arg["nombre"], arg.get("thread")).result(timeout=policy()["credito"]["timeout_extraccion_s"])
            return {"docs": [{"run": arg["run"], "nombre": arg["nombre"], "campos": campos}]}
        except Exception as e:
            return {"docs": [{"run": arg["run"], "nombre": arg["nombre"], "error": str(e) or "3 min sin respuesta"}]}


def c_consolidar(st: Estado, config) -> Command[Literal["esperar", "c_decidir"]]:
    exp = dict(st["expediente"])
    items = [d for d in st.get("docs", []) if d["run"] == st["run"]]
    errores = [f"{d['nombre']}: {d['error']}" for d in items if "error" in d]
    validados = dict(exp.get("documentos_validados") or {})
    for d in items:
        if "campos" in d:
            validados[d["campos"]["tipo"]] = d["campos"]
    for tipo, campos in validados.items():  # evidencia suficiente: el DNI de los documentos coincide con la solicitud
        if campos.get("dni") and campos["dni"] != exp["dni"]:
            errores.append(f"{tipo}: el DNI {campos['dni']} no coincide con el de la solicitud")
    exp["documentos_validados"] = validados
    dec = decide_booleano("evidencia_suficiente", not errores, evidencia={"errores": errores, "docs": list(validados)})
    gov.registrar_decision(thread(config), dec)
    gov.trazar(thread(config), P, "c_consolidar", A5, "documentos", {"validados": list(validados), "errores": errores})
    crm.actualizar_expediente(exp["id"], datos=exp)
    if errores:
        return Command(update={"expediente": exp, "mensajes": [nota(
            "⚠️ " + A5 + " no pudo validar: " + "; ".join(errores) + ". Analista: revisa y corrige los datos desde la "
            "bandeja del backoffice (ej. «dni 45781236 ingreso neto 5680»).")],
            "espera": {"tipo": "hitl_datos", "retorno": "c_hitl_datos", "roles": roles_de("corregir_datos"),
                       "descripcion": "el analista corrige los datos"}}, goto="esperar")
    return Command(update={"expediente": exp}, goto="c_decidir")


def c_hitl_datos(st: Estado, config) -> Command[Literal["esperar", "c_decidir"]]:
    ev = st.get("evento") or {}
    if not puede(ev.get("rol", "cliente"), "corregir_datos"):
        return Command(update={"mensajes": [m(A8, "Un analista está revisando tus documentos; te aviso en cuanto avancemos.")]},
                       goto="esperar")
    exp = dict(st["expediente"])
    t = norm(ev.get("texto", ""))
    dni = re.search(r"\b(\d{8,9})\b", t)
    ing = re.search(r"(?:ingreso|neto|sueldo)\D{0,15}(\d[\d,\.]*)", t)
    val = dict(exp.get("documentos_validados") or {})
    if dni:
        val["dni"] = {"tipo": "dni", "dni": dni.group(1), "nombres": exp.get("nombre"), "apellidos": "", "manual": True}
        exp["dni"] = dni.group(1)
    if ing:
        val["boleta"] = {"tipo": "boleta", "dni": exp["dni"], "ingreso_neto": monto(ing.group(1)), "manual": True}
    exp["documentos_validados"] = val
    gov.trazar(thread(config), P, "c_hitl_datos", "analista", "datos_corregidos", {"docs": list(val)})
    return Command(update={"expediente": exp, "espera": {},
                           "mensajes": [nota("✔ Analista corrigió los datos. El flujo vuelve al agente.")]}, goto="c_decidir")


# ---------- 7-8. A6 elige la entidad · compuerta HITL ----------
def c_decidir(st: Estado, config) -> Command[Literal["esperar", "c_enviar"]]:
    exp = st["expediente"]
    try:
        dec, info = elegir_entidad(exp)
    except FalloAgente as e:
        return Command(update={"mensajes": [nota(f"⚠️ {A6} falló ({e}). Analista: indica la entidad a usar (bandeja del backoffice).")],
                               "espera": {"tipo": "hitl_decision", "retorno": "c_hitl_dec",
                                          "roles": roles_de("validar_decision_credito"), "descripcion": "el analista elige la entidad"}},
                       goto="esperar")
    aviso_entidad = []
    pref = exp.get("entidad_preferida")
    if pref and pref in info["evaluacion"] and pref != info["entidad"]:
        ev_pref = info["evaluacion"][pref]
        if ev_pref["elegible"]:  # A6: se respeta la entidad que pidió el cliente si cumple sus criterios
            dec.opcion, info = pref, {**info, "entidad": pref, "motivo": (
                f"es la entidad que pediste y cumple sus criterios con cuota estimada de S/ {ev_pref['cuota']:,.2f} "
                f"({ev_pref['ratio']:.0%} del ingreso) a {ev_pref['tasa_anual']}% anual")}
        else:
            aviso_entidad.append(m(A8, f"{pref} no puede evaluar esta solicitud ({'; '.join(ev_pref['motivos'])}); "
                                       f"te proponemos {info['entidad']}."))
    did = gov.registrar_decision(thread(config), dec)
    exp = {**exp, "entidad_propuesta": info["entidad"], "motivo_entidad": info["motivo"], "decision_id": did, "p_entidad": dec.p}
    detalle = f"propone {info['entidad']} (p={dec.p:.2f}, {dec.backend}): {info['motivo']}."
    resumen = f"{A6} {detalle}"
    if dec.ruta != "auto":
        motivo = "monto crítico" if dec.evidencia.get("critica") else (
            "baja confianza" if info["evaluacion"][dec.opcion]["elegible"] else "sin entidad elegible")
        elegibles = [n for n, e in info["evaluacion"].items() if e["elegible"]]
        return Command(update={"expediente": exp, "mensajes": [nota(
            f"🔒 Decisión de {motivo}: {resumen} Elegibles: {', '.join(elegibles) or 'ninguna'}. "
            "Analista: en la bandeja del backoffice responde «apruebo», «rechazo» o el nombre de otra entidad.")],
            "espera": {"tipo": "hitl_decision", "retorno": "c_hitl_dec", "roles": roles_de("validar_decision_credito"),
                       "descripcion": "el analista valida la entidad"}}, goto="esperar")
    return Command(update={"expediente": {**exp, "entidad": info["entidad"]},
                           "mensajes": aviso_entidad + [nota(detalle[:1].upper() + detalle[1:], A6)]},
                   goto="c_enviar")


def c_hitl_dec(st: Estado, config) -> Command[Literal["esperar", "c_enviar"]]:
    ev = st.get("evento") or {}
    if not puede(ev.get("rol", "cliente"), "validar_decision_credito"):
        return Command(update={"mensajes": [m(A8, "Tu expediente está en validación con un analista de créditos.")]},
                       goto="esperar")
    exp = dict(st["expediente"])
    t = norm(ev.get("texto", ""))
    elegida = next((e["entidad"] for e in crm.entidades() if norm(e["entidad"]) in t), None)
    if not elegida:
        dec = decide_texto("aprobacion_humana", ev.get("texto", ""))
        if dec.ruta == "auto" and dec.opcion == "aprueba" and exp.get("entidad_propuesta"):
            elegida = exp["entidad_propuesta"]
        else:
            return Command(update={"mensajes": [nota("Analista: indica el nombre de la entidad a la que se enviará el expediente.")]},
                           goto="esperar")
    gov.registrar_feedback(exp.get("decision_id"), "entidad", exp.get("p_entidad", 0), exp.get("entidad_propuesta"),
                           elegida, ev.get("rol"))
    gov.trazar(thread(config), P, "c_hitl_dec", "analista", "entidad_validada", {"entidad": elegida})
    return Command(update={"expediente": {**exp, "entidad": elegida}, "espera": {},
                           "mensajes": [nota(f"✔ Analista validó la entidad: {elegida}. El flujo vuelve al agente.")]},
                   goto="c_enviar")


# ---------- 9. A7 envía a la entidad (reintentos) ----------
def c_enviar(st: Estado, config) -> Command[Literal["c_respuesta", "__end__"]]:
    exp = st["expediente"]
    pol = policy()["credito"]
    for intento in range(1, pol["reintentos_envio"] + 1):
        try:
            ack = entidades.enviar_expediente(exp["entidad"], exp)
            crm.actualizar_expediente(exp["id"], entidad=exp["entidad"], estado="procesando", datos={**exp, "ack": ack})
            gov.trazar(thread(config), P, "c_enviar", A7, "expediente_enviado", {"entidad": exp["entidad"], "ack": ack, "intento": intento})
            return Command(update={"expediente": {**exp, "ack": ack},
                                   "mensajes": [nota(f"📤 Expediente {exp['id']} enviado a {exp['entidad']} (acuse {ack}).", A7)]},
                           goto="c_respuesta")
        except entidades.ErrorEnvio as e:
            gov.trazar(thread(config), P, "c_enviar", A7, "error_envio", {"intento": intento, "error": str(e)})
            if intento < pol["reintentos_envio"]:
                time.sleep(settings.retry_wait_seconds)  # 5 min en producción
    crm.alerta("equipo_tecnico", f"Envío a {exp['entidad']} falló {pol['reintentos_envio']} veces ({exp['id']})")
    return Command(update={"mensajes": [nota(f"❌ Reintentos agotados ({pol['reintentos_envio']}). Una persona enviará el expediente "
                                             "a mano y se alertó al equipo técnico."),
                                        m(A8, "Tuvimos un inconveniente técnico con la entidad; un analista enviará tu expediente manualmente.")],
                           "desenlace": "Derivado a gestión manual"}, goto="__end__")


# ---------- 10-11. Respuesta de la entidad ----------
def c_respuesta(st: Estado, config) -> Command[Literal["esperar", "__end__"]]:
    exp = st["expediente"]
    previas = st.get("espera") or {}
    r = entidades.consultar_respuesta(exp["entidad"], exp)
    gov.trazar(thread(config), P, "c_respuesta", "trazabilidad", "respuesta_entidad", {"entidad": exp["entidad"], "respuesta": r})
    if r is None and previas.get("tipo") == "espera_entidad":  # se volvió a consultar y sigue en evaluación
        return Command(update={"espera": previas, "mensajes": [m(A8, f"Tu expediente sigue en evaluación en {exp['entidad']}; "
                                                                     "te avisaremos apenas responda.")]}, goto="esperar")
    if r is None:
        return Command(update={"mensajes": [nota(f"⏳ {exp['entidad']} aún no responde. Seguimiento manual a los "
                                                 f"{policy()['credito']['espera_entidad_dias']} días si no responde.")],
                               "espera": {"tipo": "espera_entidad", "retorno": "c_espera_entidad",
                                          "roles": ["cliente", "asesor", "analista", "jefe", "sistema"],
                                          "descripcion": f"respuesta de {exp['entidad']}",
                                          # al volver a consultar no se pierde lo ya esperado (plazo de 10 días)
                                          "horas": previas.get("horas", 0) if previas.get("tipo") == "espera_entidad" else 0}},
                       goto="esperar")
    ctx = {"entidad": exp["entidad"], "modelo": exp["modelo"], "plazo_meses": exp["plazo_meses"],
           "cuota": r.get("cuota"), "detalle": r.get("detalle")}
    resultado = {"expediente": exp["id"], "entidad": exp["entidad"], "modelo": exp["modelo"],
                 "plazo_meses": exp["plazo_meses"], "cuota": r.get("cuota")}   # hechos para el supervisor
    if r["resultado"] == "aprobada":
        crm.actualizar_expediente(exp["id"], estado="aprobado")
        return Command(update={"mensajes": [_a8(st, config, "credito_aprobado", ctx)], "desenlace": "Crédito aprobado",
                               "resultado": resultado}, goto="__end__")
    if r["resultado"] == "rechazada":
        crm.actualizar_expediente(exp["id"], estado="rechazado")
        return Command(update={"mensajes": [_a8(st, config, "credito_rechazado", ctx)], "desenlace": "Crédito rechazado",
                               "resultado": resultado}, goto="__end__")
    msg = _a8(st, config, "documento_adicional", {"entidad": exp["entidad"], "documento": r["documento"]})
    return Command(update={"mensajes": [msg],
                           "espera": {"tipo": "documento_adicional", "retorno": "c_doc_adicional", "roles": ["cliente"],
                                      "descripcion": f"{r['documento']} (3 días)", "horas": 0}}, goto="esperar")


def c_espera_entidad(st: Estado, config) -> Command[Literal["esperar", "c_respuesta", "__end__"]]:
    ev, esp = st.get("evento") or {}, dict(st.get("espera") or {})
    if not ev.get("horas"):  # llegó la respuesta por webhook o el cliente pregunta: se vuelve a consultar a la entidad
        return Command(update={"espera": esp}, goto="c_respuesta")
    esp["horas"] = esp.get("horas", 0) + (ev.get("horas") or 0)
    dias = esp["horas"] / 24
    if dias >= policy()["credito"]["espera_entidad_dias"]:
        exp = st["expediente"]
        crm.alerta("analista", f"{exp['entidad']} sin respuesta en 10 días ({exp['id']})")
        return Command(update={"espera": {}, "desenlace": "Seguimiento manual iniciado",
                               "mensajes": [nota(f"⏰ {dias:g} días sin respuesta de {exp['entidad']}: el analista inicia el seguimiento manual."),
                                            m(A8, "Tu expediente sigue en evaluación; un analista está haciendo seguimiento directo con la entidad.")]},
                       goto="__end__")
    return Command(update={"espera": esp, "mensajes": [nota(f"⏳ Día {dias:g} de 10 esperando a {st['expediente']['entidad']}.")]},
                   goto="esperar")


def c_doc_adicional(st: Estado, config) -> Command[Literal["esperar", "c_enviar", "__end__"]]:
    ev, esp = st.get("evento") or {}, dict(st.get("espera") or {})
    exp = dict(st["expediente"])
    if ev.get("horas"):
        esp["horas"] = esp.get("horas", 0) + ev["horas"]
        if esp["horas"] / 24 >= policy()["credito"]["espera_documento_dias"]:
            crm.alerta("asesor", f"Cliente no envió el documento adicional ({exp['id']})")
            return Command(update={"espera": {}, "desenlace": "Expediente escalado al asesor",
                                   "mensajes": [nota("⏰ 3 días sin el documento: el expediente se escala al asesor comercial."),
                                                m(A8, "Un asesor comercial se comunicará contigo para ayudarte con el documento pendiente.")]},
                           goto="__end__")
        return Command(update={"espera": esp, "mensajes": [nota(f"⏱ {esp['horas'] / 24:g} días esperando el documento.")]},
                       goto="esperar")
    texto = ev.get("texto", "")
    nombres = documentos.mencionados(texto)
    try:
        campos = _extraer(nombres[0], thread(config)) if nombres else extraer_documento(texto)
        if documentos.validar_esquema(campos) or campos.get("tipo") == "desconocido":
            raise ValueError("documento incompleto")
    except Exception:
        return Command(update={"mensajes": [m(A8, "No pude leer el documento. Súbelo con el clip 📎 (PDF o foto nítida) "
                                                  "o pega el texto de tu boleta de pago.")]}, goto="esperar")
    exp["documentos_validados"] = {**exp.get("documentos_validados", {}), campos["tipo"]: campos}
    crm.actualizar_expediente(exp["id"], datos=exp)
    gov.trazar(thread(config), P, "c_doc_adicional", A5, "documento_adjuntado", {"tipo": campos["tipo"]})
    return Command(update={"expediente": exp, "espera": {},
                           "mensajes": [nota(f"📎 Documento adicional ({campos['tipo']}) adjuntado y validado. Se reenvía a {exp['entidad']}.", A5)]},
                   goto="c_enviar")


NODOS = {f.__name__: f for f in [c_extraer, c_validar, c_idempotencia, c_vehiculo, c_registrar, c_orquestar, c_acuse,
                                 c_doc, c_consolidar, c_hitl_datos, c_decidir, c_hitl_dec, c_enviar, c_respuesta,
                                 c_espera_entidad, c_doc_adicional]}
FAN_IN = ("c_consolidar", ["c_doc", "c_acuse"])
# Nodos a los que puede volver `esperar` (espera.retorno): declarados para que LangGraph dibuje esas aristas
RETORNOS = ["c_extraer", "c_hitl_datos", "c_hitl_dec", "c_espera_entidad", "c_doc_adicional", "__end__"]


def subgrafo():
    """AG-02 como subgrafo con estado privado (aislamiento de contexto). Hereda el checkpointer del supervisor."""
    g = StateGraph(Estado, input_schema=Entrada, output_schema=Salida)
    for nombre, fn in NODOS.items():
        g.add_node(nombre, fn)
    g.add_node("esperar", esperar)
    g.add_edge(START, "c_extraer")
    destino, origenes = FAN_IN
    for o in origenes:
        g.add_edge(o, destino)
    g.add_conditional_edges("esperar", volver, RETORNOS)
    return g.compile(name="ag02_expedientes")
