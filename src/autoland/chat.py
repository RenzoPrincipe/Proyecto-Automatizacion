"""Motor del chat: la ÚNICA caja de texto conversa con toda la automatización.

- Mensaje normal              -> nuevo flujo (supervisor) o reanuda la espera pendiente (interrupt).
- /rol cliente|asesor|jefe|analista -> cambia quién escribe (las compuertas HITL validan el rol).
- /avanzar 12h | 3d           -> reloj simulado para los temporizadores del BPMN.
- /corregir campo valor       -> el supervisor humano sobrescribe un dato del proceso en espera (update_state).
- /historial                  -> checkpoints del hilo (get_state_history).
- /investigar pregunta        -> analista virtual (Deep Agent, solo personal), en un hilo propio.
- /canal whatsapp|llamada|visita, /estado, /reporte, /trazas, /docs, /reiniciar, /ayuda.

Los mensajes se producen en streaming (grafo.stream con subgraphs=True): cada nodo que termina
emite sus mensajes; `responder_stream` los entrega uno a uno (API /api/chat/stream) y
`responder` los junta en una sola respuesta (API /api/chat).
"""
from __future__ import annotations

import logging
import re
import threading
from collections.abc import Iterator

from langgraph.types import Command, StateSnapshot

from autoland import governance as gov
from autoland import bandeja, buzon, moderacion, planificador, postventa, robustez, tenant
from autoland.knowledge.pii import enmascarar
from autoland.agents.extraccion import extraer_correo, modelo_valido, sede_valida
from autoland.config import env
from autoland.decision.politica import ROLES, puede
from autoland.graphs.supervisor import ESPECIALISTAS, grafo
from autoland.llm.esquemas import ConsultaReserva, SolicitudCredito
from autoland.reporting import revision_moderacion, tablero
from autoland.tools import crm, documentos

log = logging.getLogger(__name__)

AYUDA = """**Comandos** (todo se hace desde esta misma caja de texto)
- `/rol cliente|asesor|jefe|analista` — cambiar quién escribe (para las aprobaciones HITL)
- `/avanzar 12h` o `/avanzar 3d` — adelantar el reloj simulado (recordatorios y plazos)
- `/canal whatsapp|llamada|visita` — canal del cliente
- `/estado` — en qué paso está el proceso · `/trazas` — últimas trazas
- `/corregir campo valor` — corregir un dato del proceso en espera (asesor, jefe o analista)
- `/historial` — checkpoints de la conversación (asesor, jefe o analista)
- `/investigar pregunta` — analista virtual (Deep Agent) para preguntas de gestión (asesor, jefe o analista)
- `/reporte` — tablero A9 (asesor, jefe o analista) · `/docs` — documentos de ejemplo
- `/rechazos` — pedidos rechazados y respuestas frenadas por la moderación, para revisión humana (asesor, jefe o analista)
- `/nuevo` — nueva conversación · `/reiniciar` — restaurar CRM a la semilla

**Pruébalo:** «Hola, quiero reservar un Tucson en Trujillo con 8% de descuento» o
«Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla con inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt»."""

# Campos que un supervisor humano puede corregir con /corregir (update_state), por clave del estado privado
CORREGIBLES = {"consulta": (ConsultaReserva, {"modelo", "sede", "descuento_pct", "canal", "condicion"}),
               "solicitud": (SolicitudCredito, {"nombre", "ingreso_mensual", "modelo", "cuota_inicial", "plazo_meses"})}

ASISTENTE = "Asistente"
_sesiones: dict[str, dict] = {}
_locks: dict[str, threading.Lock] = {}


def _sesion(tid: str) -> dict:
    return _sesiones.setdefault(tid, {"rol": "cliente", "canal": "whatsapp"})


def _cfg(tid: str) -> dict:
    # run_name / tags / metadata: así se agrupa cada conversación en LangSmith
    return {"configurable": {"thread_id": tid}, "recursion_limit": 100, "run_name": "autoland_chat",
            "tags": ["autoland"], "metadata": {"thread_id": tid}}


def _espera_activa(tid: str) -> tuple[dict | None, StateSnapshot | None]:
    """(valor del interrupt pendiente, snapshot del subgrafo que espera) o (None, None)."""
    snap = grafo().get_state(_cfg(tid), subgraphs=True)
    for t in snap.tasks:
        if t.interrupts:
            sub = t.state if isinstance(t.state, StateSnapshot) else None
            return (t.interrupts[0].value or {}), sub
    return None, None


def _pendiente(tid: str) -> dict | None:
    return _espera_activa(tid)[0]


def _valores(tid: str) -> dict:
    """Valores del supervisor + los del subgrafo en curso (si un especialista está esperando)."""
    snap = grafo().get_state(_cfg(tid), subgraphs=True)
    vals = dict(snap.values)
    for t in snap.tasks:
        if isinstance(t.state, StateSnapshot):
            vals.update({k: v for k, v in t.state.values.items() if k != "mensajes"})
    return vals


def _eventos(tid: str, entrada) -> Iterator[dict]:
    """Ejecuta el grafo en streaming y emite cada mensaje apenas el nodo que lo produce termina."""
    for ns, chunk in grafo().stream(entrada, _cfg(tid), stream_mode="updates", subgraphs=True):
        for nodo, upd in chunk.items():
            # la salida del subgrafo hacia el supervisor repite los mensajes que ya se emitieron desde dentro
            if not isinstance(upd, dict) or (not ns and nodo in ESPECIALISTAS.values()):
                continue
            yield from upd.get("mensajes") or []


def _info(tid: str) -> dict:
    s = _sesion(tid)
    pend = _pendiente(tid)
    vals = _valores(tid)
    return {"rol": s["rol"], "canal": s["canal"],
            "espera": ({"descripcion": pend.get("descripcion"), "roles": pend.get("roles")} if pend else None),
            "desenlace": vals.get("desenlace") or None, "proceso": vals.get("proceso")}


def _sis(texto: str) -> list[dict]:
    return [{"agente": "Sistema", "texto": texto, "estilo": "sistema"}]


def _corregir(tid: str, rol: str, partes: list[str]) -> list[dict]:
    """El supervisor humano inspecciona el estado y sobrescribe un dato (update_state) sin perder la espera."""
    if not puede(rol, "corregir_estado"):
        return _sis("Solo asesor, jefe o analista pueden corregir datos (/rol asesor).")
    esp, sub = _espera_activa(tid)
    if sub is None:
        return _sis("No hay ningún proceso en espera en esta conversación.")
    clave = next((k for k in CORREGIBLES if k in sub.values), None)
    if clave is None:
        return _sis("El proceso en espera no tiene datos corregibles.")
    esquema, campos = CORREGIBLES[clave]
    if len(partes) < 3 or partes[1] not in campos:
        return _sis(f"Uso: /corregir campo valor · campos de {clave}: {', '.join(sorted(campos))}")
    campo, valor = partes[1], " ".join(partes[2:])
    v = getattr(esquema.model_validate({campo: valor}), campo)  # contrato Pydantic (tolerante)
    if campo == "modelo":
        v = modelo_valido(v)
    elif campo == "sede":
        v = sede_valida(v)
    if v is None:
        return _sis(f"Valor inválido para {campo}: «{valor}».")
    grafo().update_state(sub.config, Command(update={clave: {**sub.values[clave], campo: v}}, goto="esperar"))
    gov.trazar(tid, "chat", "corregir", rol, "update_state", {"clave": clave, "campo": campo, "valor": v})
    return _sis(f"✔ {rol} corrigió {clave}.{campo} = {v} (update_state). "
                f"El proceso sigue esperando: {esp.get('descripcion', '—')}.")


def _historial(tid: str, rol: str) -> list[dict]:
    if not puede(rol, "ver_historial"):
        return _sis("El historial de checkpoints es para asesor, jefe o analista (/rol asesor).")
    filas = []
    for i, h in enumerate(grafo().get_state_history(_cfg(tid))):
        if i >= 10:
            break
        paso = h.metadata.get("step") if h.metadata else "?"
        sig = ", ".join(h.next) or "fin"
        filas.append(f"`{(h.created_at or '')[11:19]}` paso {paso} · siguiente: {sig} · "
                     f"mensajes: {len(h.values.get('mensajes', []))} · desenlace: {h.values.get('desenlace') or '—'}")
    _, sub = _espera_activa(tid)
    if sub is not None:
        n = sum(1 for _ in grafo().get_state_history(sub.config))
        filas.insert(0, f"Subgrafo en espera: {sub.config['configurable'].get('checkpoint_ns', '').split(':')[0]} "
                        f"({n} checkpoints propios, siguiente: {', '.join(sub.next) or 'fin'})")
    return _sis("**Checkpoints (más reciente primero)**\n" + "\n".join(filas) if filas else "Sin checkpoints aún.")


# Comandos que simulan lo que en la demo hace el sistema real (rol de la sesión, planificador, backoffice)
COMANDOS_DE_PRUEBA = {"/rol", "/canal", "/avanzar", "/corregir", "/historial", "/trazas", "/reiniciar"}


def _comando(tid: str, texto: str) -> Iterator[dict]:
    s = _sesion(tid)
    partes = texto.strip().split()
    cmd, arg = partes[0].lower(), (partes[1].lower() if len(partes) > 1 else "")
    if cmd in COMANDOS_DE_PRUEBA and env("PERMITIR_COMANDOS_PRUEBA", "0") != "1":
        # DEM-03: fuera de las pruebas el rol sale de la sesión del backoffice y el reloj es el planificador real
        yield from _sis("Ese comando es solo para las pruebas. El personal decide desde el backoffice (/backoffice).")
    elif cmd == "/ayuda":
        yield from _sis(AYUDA)
    elif cmd == "/rol":
        if arg not in ROLES:
            yield from _sis(f"Roles válidos: {', '.join(sorted(ROLES))}")
        else:
            s["rol"] = arg
            yield from _sis(f"Ahora escribes como **{arg}**.")
    elif cmd == "/canal":
        if arg not in {"whatsapp", "llamada", "visita"}:
            yield from _sis("Canales: whatsapp, llamada, visita")
        else:
            s["canal"] = arg
            yield from _sis(f"Canal del cliente: **{arg}**.")
    elif cmd == "/avanzar":
        m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([hd])", "".join(partes[1:]).lower())
        if not m:
            yield from _sis("Uso: /avanzar 12h  ·  /avanzar 3d")
        elif _pendiente(tid) is None:
            yield from _sis("No hay ningún temporizador corriendo en esta conversación.")
        else:
            horas = float(m.group(1)) * (24 if m.group(2) == "d" else 1)
            yield from _sis(f"⏩ Reloj +{m.group(1)}{m.group(2)}")
            yield from _eventos(tid, Command(resume={"texto": "", "rol": s["rol"], "horas": horas}))
    elif cmd == "/estado":
        i = _info(tid)
        esp = i["espera"]
        yield from _sis(f"Proceso: **{i['proceso'] or '—'}** · rol: {i['rol']} · canal: {i['canal']}\n"
                        + (f"En espera de: {esp['descripcion']} (roles: {', '.join(esp['roles'] or [])})" if esp
                           else f"Último desenlace: {i['desenlace'] or '—'}"))
    elif cmd == "/trazas":
        filas = gov.trazas_de(tid, 12)
        yield from _sis("\n".join(f"`{f['ts'][11:]}` {f['nodo']} · {f['agente']} · {f['evento']}" for f in reversed(filas))
                        or "Sin trazas aún.")
    elif cmd == "/corregir":
        yield from _corregir(tid, s["rol"], partes)
    elif cmd == "/historial":
        yield from _historial(tid, s["rol"])
    elif cmd == "/investigar":
        pregunta = texto.strip()[len("/investigar"):].strip()
        if not puede(s["rol"], "investigar"):
            yield from _sis("El analista virtual es para asesor, jefe o analista (/rol jefe).")
        elif not pregunta:
            yield from _sis("Uso: /investigar ¿cómo van las reservas confirmadas por sede?")
        else:
            # Hilo propio: la investigación no interrumpe un proceso que esté esperando en esta conversación.
            yield from _sis("🔎 El analista virtual está planificando y delegando en sus subagentes…")
            yield from _eventos(f"{tid}::analista", {"entrada": pregunta, "rol": s["rol"], "canal": s["canal"],
                                                     "modo": "investigar"})
    elif cmd == "/reporte":
        if not puede(s["rol"], "ver_reporte"):
            yield from _sis("El tablero A9 es para asesor, jefe o analista (/rol asesor).")
        else:
            yield {"agente": "A9 · Reportería", "texto": tablero(), "estilo": "agente"}
    elif cmd == "/rechazos":
        if not puede(s["rol"], "revisar_rechazos"):
            yield from _sis("La revisión de rechazos es para asesor, jefe o analista (/rol jefe).")
        else:
            yield from _sis(revision_moderacion())
    elif cmd == "/docs":
        docs = documentos.disponibles(tid)
        yield from _sis("Documentos de esta conversación: " + ", ".join(docs) if docs else
                        "Aún no subiste documentos: usa el clip 📎 junto a la caja de texto (PDF o imagen).")
    elif cmd == "/reiniciar":
        crm.reset()
        yield from _sis("CRM restaurado a la semilla (inventario, reservas y expedientes).")
    else:
        yield from _sis("Comando no reconocido. Escribe /ayuda")


# ---------------- red de seguridad (robustez.py) ----------------
def _asistente(texto: str) -> dict:
    return {"agente": ASISTENTE, "texto": texto, "estilo": "agente"}


def _derivar(tid: str, motivo: str) -> Iterator[dict]:
    """Deriva a un asesor humano: alerta en el CRM + traza. El trámite en curso (si lo hay) se conserva."""
    s = _sesion(tid)
    crm.alerta("asesor", f"Conversación {tid}: el cliente necesita un asesor humano ({motivo}). Canal: {s['canal']}.")
    gov.trazar(tid, "chat", "derivacion", "Sistema", "derivacion_humana", {"motivo": motivo})
    yield _asistente(f"Listo, avisé a un asesor humano; te contactará por {s['canal']} en breve. "
                     "Tu conversación queda registrada y mientras tanto puedo seguir ayudándote aquí.")


def _reiniciar(tid: str, texto: str) -> Iterator[dict]:
    """Cancela lo que esté en curso (libera vehículos bloqueados) y borra el hilo: la conversación empieza de cero."""
    liberados = crm.cancelar_de_hilo(tid)
    grafo().checkpointer.delete_thread(tid)
    _sesion(tid).update(ultima_firma=(), repeticiones=0)
    gov.trazar(tid, "chat", "reiniciar", "Sistema", "conversacion_reiniciada", {"vehiculos_liberados": liberados})
    yield _asistente(texto)


def _en_revision(tid: str, texto: str, pend: dict) -> Iterator[dict]:
    """El trámite espera al personal: el cliente no lo reanuda; su mensaje lo responde el asistente."""
    from autoland.agents import consultor

    r = consultor.responder(texto, tid)
    if r and r.get("texto"):
        yield _asistente(r["texto"])
    yield _asistente(f"Tu trámite está en revisión ({pend.get('descripcion', 'pendiente')}); te avisaremos apenas "
                     f"tengamos respuesta. {robustez.SALIDAS}")


def _turno(tid: str, texto: str) -> Iterator[dict]:
    """Un mensaje del cliente/personal: primero la red de seguridad, luego el grafo (nuevo flujo o reanudar espera)."""
    s = _sesion(tid)
    pend = _pendiente(tid)
    u = robustez.universal(texto) if s["rol"] == "cliente" else None
    ver = moderacion.moderar_entrada(texto)  # capa 1: Llama Guard + reglas, antes del grafo y del LLM
    if ver.fuente == "respaldo_reglas":
        gov.trazar(tid, "chat", "moderacion", "Sistema", "moderador_respaldo", {})
    if not ver.seguro:  # ni el grafo ni el LLM ven el pedido; un trámite en espera sigue intacto
        gov.trazar(tid, "chat", "moderacion", ASISTENTE, "pedido_rechazado",
                   {"motivos": list(ver.categorias), "fuente": ver.fuente, "rol": s["rol"],
                    "texto": enmascarar(texto)[:300]})  # para la revisión humana (/rechazos), sin datos personales
        yield _asistente((robustez.RECHAZO_TERCEROS if ver.categorias == ("terceros",) else robustez.RECHAZO)
                         + (f"\n\nTu trámite sigue en pausa: {pend.get('descripcion')}." if pend else ""))
    elif ver.dudoso and pend is None:  # propósito desconocido y el juez no respondió: ni rechazo ni respuesta libre
        gov.trazar(tid, "chat", "moderacion", ASISTENTE, "proposito_dudoso", {"proposito": ver.proposito[:120]})
        yield _asistente(robustez.NEUTRAL)
    elif u == "asesor":
        yield from _derivar(tid, "lo pidió el cliente")
    elif u == "ayuda":
        yield _asistente(robustez.AYUDA_CLIENTE + (f"\n\nTienes un trámite en curso: {pend.get('descripcion')}." if pend else ""))
    elif u == "reiniciar":
        if pend is None and not grafo().get_state(_cfg(tid)).values:  # ya está vacía: no hay nada que borrar
            yield _asistente("Ya estamos empezando de cero. Cuéntame qué necesitas: reservar un vehículo, "
                             "tramitar un crédito vehicular o hacer una consulta.")
        else:
            yield from _reiniciar(tid, "Listo, empezamos de nuevo. ¿En qué te ayudo? Puedo reservar un vehículo, "
                                       "tramitar un crédito vehicular o responder tus consultas.")
    elif u == "cancelar" and (pend or {}).get("tipo") not in robustez.ESPERAS_CON_DESVIO:
        if pend is None:  # sin trámite en curso: ¿hay una reserva confirmada que quiera anular? (A13)
            yield _asistente(postventa.anular(texto, tid, explicito=True))
        else:
            yield from _reiniciar(tid, "Listo, cancelé tu trámite en curso. ¿En qué más te ayudo?")
    elif pend is None and s["rol"] == "cliente" and (resp := postventa.atender(texto, tid)):
        # estado, anulación, qué sigue, parte de pago o simulación: sin abrir un trámite nuevo
        yield {"agente": resp[0], "texto": resp[1], "estilo": "agente"}
    elif pend is not None and s["rol"] == "cliente" and pend.get("roles") and "cliente" not in pend["roles"]:
        yield from _en_revision(tid, texto, pend)
    else:
        entrada = (Command(resume={"texto": texto, "rol": s["rol"], "horas": 0}) if pend is not None
                   else {"entrada": texto, "rol": s["rol"], "canal": s["canal"], "modo": ""})
        yield from _eventos(tid, entrada)


def _con_red(tid: str, texto: str) -> Iterator[dict]:
    """Envuelve el turno: entrada saneada, sin respuestas vacías y con detector de bucles."""
    s = _sesion(tid)
    texto, recortado = robustez.sanear(texto)
    if s["rol"] == "cliente" and (correo := extraer_correo(texto)):  # INT-01: el correo vale para toda la conversación
        crm.guardar_correo(tid, correo)
    if recortado:
        yield from _sis(f"Tu mensaje era muy largo; tomé los primeros {robustez.MAX_CARACTERES} caracteres.")
    emitidos: list[dict] = []
    for msg in _turno(tid, texto):
        emitidos.append(msg)
        yield msg
    if s["rol"] != "cliente":
        return
    if not robustez.visibles(emitidos):
        gov.trazar(tid, "chat", "red_seguridad", "Sistema", "respuesta_vacia", {"texto": texto[:200]})
        yield _asistente(f"No logré procesar tu mensaje. ¿Puedes escribirlo de otra forma? {robustez.SALIDAS}")
        return
    f = robustez.firma(emitidos)
    s["repeticiones"] = s.get("repeticiones", 0) + 1 if f == s.get("ultima_firma") else 0
    s["ultima_firma"] = f
    if s["repeticiones"] == 1:
        gov.trazar(tid, "chat", "red_seguridad", "Sistema", "bucle_detectado", {"repeticiones": 1})
        yield _asistente("Parece que no nos estamos entendiendo. Respóndeme con el dato que te pedí o escribe "
                         "«cancelar», «empezar de nuevo» o «hablar con un asesor».")
    elif s["repeticiones"] >= 2:
        gov.trazar(tid, "chat", "red_seguridad", "Sistema", "bucle_detectado", {"repeticiones": s["repeticiones"]})
        s["repeticiones"] = 0
        yield from _derivar(tid, "la conversación se repitió varias veces sin avanzar")


def responder_stream(tid: str, texto: str) -> Iterator[dict]:
    """Punto de entrada único del chat, en streaming: {..., 'evento': 'mensaje'} por mensaje y al final {..., 'evento': 'fin'}.

    La concesionaria sale del prefijo de la conversación (`{tenant}:{conversación}`), nunca del texto (TEN-05)."""
    token = tenant.fijar(tenant.de_hilo(tid))
    try:
        yield from _responder_stream(tid, texto)
    finally:
        try:
            tenant._actual.reset(token)
        except ValueError:  # la API itera en otro hilo/contexto: allí el contexto se descarta solo
            pass


def _responder_stream(tid: str, texto: str) -> Iterator[dict]:
    texto = (texto or "").strip()
    lock = _locks.setdefault(tid, threading.Lock())
    with lock:
        if texto.startswith("/"):
            for msg in _comando(tid, texto):
                yield {**msg, "evento": "mensaje"}
        elif texto:
            try:
                for msg in _con_red(tid, texto):
                    yield {**msg, "evento": "mensaje"}
            except Exception as e:  # el chat nunca se cae: se informa y queda trazado
                log.exception("Error en el hilo %s", tid)
                gov.trazar(tid, "chat", "responder", "Sistema", "error", {"error": repr(e)})
                for msg in _sis(f"⚠️ Ocurrió un error interno ({type(e).__name__}). Se registró en las trazas; "
                                "un asesor revisará tu caso. Puedes escribir «empezar de nuevo» o «hablar con un asesor»."):
                    yield {**msg, "evento": "mensaje"}
        if not texto.startswith("/avanzar"):  # /avanzar (pruebas) mueve el reloj a mano: no se mezcla con el real
            _registrar_plazo(tid)
        yield {**_info(tid), "evento": "fin"}


def reanudar(tid: str, origen: str, horas: float = 0, texto: str = "", rol: str = "sistema") -> list[dict]:
    """Reanuda la espera de un hilo SIN mensaje del cliente: llegó la respuesta de la entidad (webhook) o venció un
    plazo (planificador). Los mensajes van al buzón, que la interfaz recoge por sondeo. [] si no había espera."""
    with tenant.usar(tenant.de_hilo(tid)):
        return _reanudar(tid, origen, horas, texto, rol)


def _reanudar(tid: str, origen: str, horas: float = 0, texto: str = "", rol: str = "sistema") -> list[dict]:
    lock = _locks.setdefault(tid, threading.Lock())
    with lock:
        if _pendiente(tid) is None:
            return []
        try:
            msgs = list(_eventos(tid, Command(resume={"texto": texto, "rol": rol, "horas": horas})))
        except Exception as e:  # nunca se pierde: queda trazado y el personal lo ve en las alertas
            log.exception("Error al reanudar %s (%s)", tid, origen)
            gov.trazar(tid, "chat", "reanudar", "Sistema", "error", {"error": repr(e), "origen": origen})
            crm.alerta("equipo_tecnico", f"No se pudo reanudar la conversación {tid} ({origen})")
            return []
        gov.trazar(tid, "chat", "reanudar", "Sistema", "reanudacion", {"origen": origen, "horas": horas,
                                                                       "mensajes": len(msgs)})
        buzon.guardar(tid, msgs)
        _registrar_plazo(tid)
        return msgs


def _registrar_plazo(tid: str) -> None:
    """El planificador toma (o suelta) el plazo de la espera en que quedó el hilo, y la bandeja del personal la suya."""
    try:
        planificador.registrar(tid)
        bandeja.registrar(tid, _pendiente(tid), _valores(tid))
    except Exception:
        log.exception("No se pudo registrar la espera de %s", tid)


def responder(tid: str, texto: str) -> dict:
    """Punto de entrada único del chat (respuesta completa)."""
    mensajes, fin = [], {}
    for ev in responder_stream(tid, texto):
        if ev.pop("evento") == "mensaje":
            mensajes.append(ev)
        else:
            fin = ev
    return {"mensajes": mensajes, **fin}
