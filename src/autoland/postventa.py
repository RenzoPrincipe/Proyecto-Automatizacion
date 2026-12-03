"""Atención de trámites que ya existen y pedidos que no abren un trámite nuevo (catálogo de casos, iteración 1).

Se atienden ANTES del orquestador, sin LLM y solo con datos del CRM (lectura, salvo la anulación):
- A10 · estado por código: «¿cómo va mi reserva RS-…?», «mi expediente EX-…», «ayer reservé un Tucson, ¿sigue separado?»
- A13 · anular una reserva CONFIRMADA de esta conversación (B1 en el BPMN): libera la unidad y deja constancia.
- A14 · simulación de cuota sin datos personales: precio del CRM + tasas de las entidades con convenio.
- A16 · qué sigue después de confirmar una reserva (texto de la política).
- C3  · auto usado como parte de pago: lo atiende un asesor (tasación); se le avisa.
Cada respuesta es determinista: ninguna cifra sale del modelo de lenguaje.
"""
from __future__ import annotations

import re

from autoland import governance as gov
from autoland.config import policy
from autoland.decision.politica import cuota_mensual
from autoland.textutil import norm
from autoland.tools import crm

CODIGO = re.compile(r"\b(RS|EX)-?([0-9A-F]{6})\b", re.I)
_ESTADO = re.compile(r"(como|que tal) (va|esta|anda|sigue)|estado de|sigue (separad|reservad|en pie|vigente)|"
                     r"ya (reserve|separe|solicite|pedi|tengo una reserva)|que paso con|novedad(es)? (de|del|sobre)")
_ANULAR = re.compile(r"\b(cancel\w*|anul\w*|ya no (quiero|deseo)|desisto|deshacer)\b.*\b(reserva|separacion|el auto|"
                     r"el carro|la unidad)\b|\b(reserva|separacion)\b.*\b(cancel\w*|anul\w*)\b")
_SIMULA = re.compile(r"cuanto (pagaria|seria la cuota|me sale|me saldria|quedaria|seria al mes|pago al mes)|simula\w*|"
                     r"cuota (mensual|aproximada|estimada|referencial)|cuanto es la cuota|de cuanto (seria|es) la cuota")
_PARTE_PAGO = re.compile(r"parte de pago|auto usado|carro usado|vehiculo usado|recib\w* (mi|autos?|carros?) usad|"
                         r"retoma|toman? (mi|tu) (auto|carro)|dejar mi (auto|carro)")
ESTADOS = {"registrada": "registrada, buscando disponibilidad", "bloqueo_provisional": "con la unidad separada",
           "propuesta_enviada": "con la propuesta enviada, esperando tu respuesta", "confirmada": "confirmada",
           "liberada": "cerrada (la unidad se liberó)", "cancelada": "cancelada", "anulada": "anulada por ti",
           "cerrada_reservado_por_otro": "cerrada: otro cliente reservó la unidad", "procesando": "en evaluación",
           "aprobado": "aprobado", "rechazado": "rechazado"}


def _personal(texto: str) -> bool:
    return bool(re.search(r"\b\d{8,9}\b", texto or ""))


# ---------------- A10 · estado ----------------
def estado(texto: str, thread_id: str) -> str | None:
    t = norm(texto)
    cod = CODIGO.search(texto or "")
    if not cod and not _ESTADO.search(t):
        return None
    if cod:
        ident = f"{cod.group(1).upper()}-{cod.group(2).upper()}"
        tabla = "consultas" if ident.startswith("RS") else "expedientes"
        filas = crm._rows(f"SELECT * FROM {tabla} WHERE id=?", (ident,))
        if not filas:
            return (f"No encontré el código {ident}. Revisa que esté bien escrito (por ejemplo RS-1A2B3C para una reserva "
                    "o EX-1A2B3C para un crédito) o escribe «hablar con un asesor».")
        gov.trazar(thread_id, "postventa", "estado", "mcp-crm", "estado_consultado", {"codigo": ident})
        return _describir(tabla, filas[0])
    propios = (crm._rows("SELECT * FROM consultas WHERE thread_id=? ORDER BY actualizado DESC LIMIT 3", (thread_id,)),
               crm._rows("SELECT * FROM expedientes WHERE thread_id=? ORDER BY actualizado DESC LIMIT 3", (thread_id,)))
    if not any(propios):
        return ("Para revisar tu trámite necesito su código: lo encuentras en la constancia o en el correo que te "
                "enviamos (por ejemplo RS-1A2B3C para una reserva o EX-1A2B3C para un crédito).")
    return "\n".join([_describir("consultas", f) for f in propios[0]] + [_describir("expedientes", f) for f in propios[1]])


def _describir(tabla: str, f: dict) -> str:
    est = ESTADOS.get(f["estado"], f["estado"])
    if tabla == "consultas":
        precio = f" · precio final US$ {int(f['precio_final']):,}" if f.get("precio_final") else ""
        return f"Reserva {f['id']}: {f['modelo']} en {f['sede']}, {est}{precio}."
    entidad = f" con {f['entidad']}" if f.get("entidad") else ""
    return f"Crédito {f['id']}: {f['modelo']}{entidad}, {est}."


# ---------------- A13 · anular una reserva confirmada ----------------
def anular(texto: str, thread_id: str, explicito: bool = False) -> str | None:
    """Anula la reserva confirmada de ESTA conversación (o la del código, si es de esta conversación).
    `explicito`: el cliente escribió solo «cancelar» y no hay otro trámite en curso."""
    t = norm(texto)
    if not (explicito or _ANULAR.search(t)):
        return None
    cod = CODIGO.search(texto or "")
    reserva = crm.reserva_confirmada(thread_id)
    if cod:
        ident = f"{cod.group(1).upper()}-{cod.group(2).upper()}"
        filas = crm._rows("SELECT * FROM consultas WHERE id=? AND thread_id=?", (ident, thread_id))
        if not filas:
            return (f"No puedo anular {ident} desde esta conversación: solo se anulan las reservas hechas aquí. "
                    "Escribe «hablar con un asesor» y te ayudamos.")
        reserva = filas[0] if filas[0]["estado"] == "confirmada" else None
    if reserva is None:
        return None if not explicito else "No tienes ningún trámite en curso ni reservas confirmadas. ¿En qué te ayudo?"
    if explicito and not _ANULAR.search(t):  # un «cancelar» suelto no anula una reserva confirmada: se pide confirmarlo
        return (f"No tienes un trámite en curso, pero sí la reserva confirmada {reserva['id']} ({reserva['modelo']}, "
                f"{reserva['sede']}). Si quieres anularla, escribe «anular mi reserva».")
    crm.liberar(reserva["vin"])
    crm.actualizar_consulta(reserva["id"], estado="anulada")
    crm.alerta("asesor", f"El cliente anuló la reserva confirmada {reserva['id']} ({reserva['modelo']}, {reserva['sede']})")
    gov.trazar(thread_id, "reserva", "anular", "mcp-crm", "reserva_anulada", {"cid": reserva["id"], "vin": reserva["vin"]})
    return (f"Listo, anulé tu reserva {reserva['id']} del {reserva['modelo']} en {reserva['sede']}; la unidad quedó "
            "liberada. Esta es tu constancia de anulación. Si cambias de opinión, puedo buscarte otra unidad.")


# ---------------- A14 · simulación de cuota ----------------
def simulacion(texto: str) -> str | None:
    from autoland.agents.extraccion import buscar_modelo, condicion_de, reglas_solicitud

    t = norm(texto)
    if not _SIMULA.search(t) or _personal(texto):
        return None
    modelo = buscar_modelo(texto)
    if not modelo:
        return ("Con gusto te simulo la cuota: dime el modelo, la cuota inicial y el plazo en meses (por ejemplo «Corolla "
                "con 20 mil de inicial a 48 meses»).")
    s = reglas_solicitud(texto)
    inicial, plazo = float(s.get("cuota_inicial") or 0), int(s.get("plazo_meses") or 48)
    conds = [condicion_de(texto)] if condicion_de(texto) else crm.condiciones_disponibles(modelo) or ["nuevo"]
    lineas = [f"Simulación referencial a {plazo} meses (la aprobación y la tasa final dependen de tu evaluación):"]
    for cond in conds:
        pr = crm.precio(modelo, cond)
        if not pr:
            continue
        monto = max(pr["precio_pen"] - inicial, 0)
        if monto <= 0:
            lineas.append(f"• {modelo} {cond} (S/ {pr['precio_pen']:,.0f}): con esa inicial no necesitas crédito.")
            continue
        cuotas = [f"{e['entidad']} S/ {cuota_mensual(monto, float(e['tasa_anual']), plazo):,.0f} ({e['tasa_anual']}%)"
                  for e in crm.entidades() if plazo <= int(e["plazo_max"]) and monto <= float(e["monto_max"])]
        lineas.append(f"• {modelo} {cond}: precio S/ {pr['precio_pen']:,.0f} − inicial S/ {inicial:,.0f} = financias "
                      f"S/ {monto:,.0f}. Cuota mensual estimada: " + (" · ".join(cuotas) or "ninguna entidad cubre ese "
                                                                          "plazo o monto"))
    minimo = policy()["credito"]["inicial_min_pct"]
    lineas.append(f"La cuota inicial mínima es {minimo:g} % del precio. ¿Quieres iniciar la solicitud? Escríbeme tu "
                  "nombre, DNI, ingreso mensual, sede y correo.")
    return "\n".join(lineas)


# ---------------- A16 · qué sigue tras confirmar ----------------
_QUE_SIGUE = re.compile(r"(que|como) (sigue|sigo|hago ahora|procede)|y ahora que|donde (pago|se paga|cancelo)|"
                        r"cuando (recojo|me entregan|paso a recoger)|siguiente paso")


def siguientes_pasos(texto: str, thread_id: str) -> str | None:
    if not _QUE_SIGUE.search(norm(texto)):
        return None
    reserva = crm.reserva_confirmada(thread_id)
    if reserva is None:
        return None
    pasos = policy()["reserva"].get("siguientes_pasos", "Acércate a la sede con tu DNI y el código de tu reserva.")
    return f"Tu reserva {reserva['id']} ({reserva['modelo']}, sede {reserva['sede']}) está confirmada. {pasos}"


# ---------------- C3 · auto como parte de pago ----------------
def parte_de_pago(texto: str, thread_id: str) -> str | None:
    if not _PARTE_PAGO.search(norm(texto)):
        return None
    crm.alerta("asesor", f"Cliente consulta por su auto usado como parte de pago (conversación {thread_id})")
    gov.trazar(thread_id, "postventa", "parte_de_pago", "Sistema", "derivacion_humana", {"motivo": "parte de pago"})
    return ("La toma de tu auto usado como parte de pago la evalúa un asesor comercial: tasa tu vehículo en la sede y ese "
            "monto se descuenta del precio. Ya le avisé para que te contacte. Mientras tanto, puedo ayudarte a elegir el "
            "modelo o a reservarlo.")


SIMULACION = "A8 · Simulación de cuota"


def atender(texto: str, thread_id: str) -> tuple[str, str] | None:
    """(agente, texto) de la primera coincidencia (en orden de prioridad) o None: el mensaje sigue al orquestador."""
    if r := (anular(texto, thread_id) or estado(texto, thread_id) or siguientes_pasos(texto, thread_id)
             or parte_de_pago(texto, thread_id)):
        return "Asistente", r
    if r := simulacion(texto):  # cifras calculadas con el CRM y la política (no del LLM): agente propio
        return SIMULACION, r
    return None
