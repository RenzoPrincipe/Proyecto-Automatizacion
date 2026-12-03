"""mcp-mensajeria: correo real por SMTP (INT-01) además del propio chat.

Cada mensaje al cliente (acuse, propuesta, recordatorio, constancia, pedido de documento, resultado del crédito) se
muestra en el chat y, si el cliente dio su correo, se envía por SMTP. Reintenta `[reintentos_mensajes.intentos]` veces;
si sigue fallando, alerta al asesor/analista. Todo envío queda en la bandeja de salida (`outbox.jsonl`) como evidencia.

Variables (.env; la contraseña la crea y la escribe el equipo, nunca va al repositorio):
  SMTP_HOST, SMTP_PORT (587 = STARTTLS · 465 = SSL), SMTP_USER, SMTP_PASSWORD (contraseña de aplicación), SMTP_FROM.
Sin SMTP_HOST, en desarrollo el correo solo queda en la bandeja de salida (aviso en el log y componente «degradado»);
en producción la API no arranca (produccion.verificar).
MENSAJERIA_FALLA=1 simula la caída del canal (solo pruebas).
"""
from __future__ import annotations

import json
import logging
import smtplib
import time
from datetime import datetime
from email.message import EmailMessage

from autoland.config import env, policy, settings
from autoland.tools import crm

log = logging.getLogger(__name__)

ASUNTOS = {"acuse": "Recibimos tu consulta", "propuesta_reserva": "Tu propuesta de reserva",
           "recordatorio": "Recordatorio de tu propuesta", "constancia_reserva": "Constancia de tu reserva",
           "reserva_cerrada": "Tu consulta de reserva", "sin_stock": "Tu consulta de reserva",
           "reservado_por_otro": "Tu consulta de reserva", "credito_aprobado": "Tu crédito vehicular fue aprobado",
           "credito_rechazado": "Respuesta a tu solicitud de crédito", "documento_adicional": "Necesitamos un documento",
           "expediente_duplicado": "Tu solicitud de crédito", "vehiculo_no_disponible": "Tu solicitud de crédito"}


class CanalNoDisponible(Exception):
    pass


def correo_obligatorio() -> bool:
    return env("CORREO_OBLIGATORIO", "1" if policy().get("mensajeria", {}).get("correo_obligatorio", True) else "0") == "1"


def con_correo(thread_id: str, datos: dict) -> dict:
    """Completa el correo con el ya registrado en la conversación y registra el nuevo si llegó uno."""
    if datos.get("correo"):
        crm.guardar_correo(thread_id, datos["correo"])
        return datos
    previo = crm.correo_de(thread_id)
    return {**datos, "correo": previo} if previo else datos


def smtp_configurado() -> bool:
    return bool(env("SMTP_HOST"))


def _conectar() -> smtplib.SMTP:
    host, puerto = env("SMTP_HOST"), int(env("SMTP_PORT", "587"))
    s = smtplib.SMTP_SSL(host, puerto, timeout=20) if puerto == 465 else smtplib.SMTP(host, puerto, timeout=20)
    if puerto != 465 and env("SMTP_STARTTLS", "1") == "1":
        s.starttls()
    if env("SMTP_USER"):
        s.login(env("SMTP_USER"), env("SMTP_PASSWORD", ""))
    return s


def _smtp(para: str, asunto: str, texto: str) -> None:
    if env("MENSAJERIA_FALLA", "0") == "1":
        raise CanalNoDisponible("El servidor de correo no responde")
    msg = EmailMessage()
    msg["From"] = env("SMTP_FROM") or env("SMTP_USER")
    msg["To"] = para
    msg["Subject"] = f"Autoland · {asunto}"
    msg.set_content(f"{texto}\n\n—\nAutoland · este correo se generó automáticamente a partir de tu conversación.")
    try:
        with _conectar() as s:
            s.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise CanalNoDisponible(f"{type(e).__name__}: {e}") from e


def _registrar(canal: str, para: str, asunto: str, texto: str, estado: str, hilo: str = "") -> None:
    from autoland import tenant

    with open(settings.runtime_dir / tenant.archivo("outbox.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "canal": canal, "para": para,
                            "hilo": hilo, "asunto": asunto, "texto": texto, "estado": estado}, ensure_ascii=False) + "\n")


def notificaciones(hilo: str, limite: int = 30) -> list[dict]:
    """Historial de avisos enviados en una conversación (DEM-02): fecha, asunto, canal y estado (sin el correo)."""
    from autoland import tenant

    ruta = settings.runtime_dir / tenant.archivo("outbox.jsonl")
    if not ruta.exists():
        return []
    filas = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if d.get("hilo") == hilo:
            filas.append({k: d.get(k) for k in ("ts", "canal", "asunto", "texto", "estado")})
    return filas[-limite:][::-1]


def enviar(canal: str, destinatario: str, texto: str, alertar_a: str = "asesor", tipo: str = "") -> bool:
    """Envía el mensaje al correo del cliente de la conversación `destinatario` (thread_id). True si salió o si el
    cliente no dio correo (el mensaje igual se muestra en el chat); False si el correo falló tras los reintentos."""
    correo = crm.correo_de(destinatario)
    asunto = ASUNTOS.get(tipo, "Novedades de tu trámite")
    if not correo:
        _registrar("chat", destinatario, asunto, texto, "solo_chat", destinatario)
        return True
    if not smtp_configurado():
        log.warning("SMTP sin configurar: el correo a %s solo queda en la bandeja de salida", destinatario)
        _registrar("correo", correo, asunto, texto, "sin_smtp", destinatario)
        return True
    intentos = policy()["reintentos_mensajes"]["intentos"]
    for i in range(1, intentos + 1):
        try:
            _smtp(correo, asunto, texto)
            _registrar("correo", correo, asunto, texto, "enviado", destinatario)
            return True
        except CanalNoDisponible as e:
            log.warning("Correo a %s falló (intento %d/%d): %s", destinatario, i, intentos, e)
            if i < intentos:
                time.sleep(settings.retry_wait_seconds)
    _registrar("correo", correo, asunto, texto, "fallido", destinatario)
    crm.alerta(alertar_a, f"No se pudo enviar el correo de la conversación {destinatario} tras {intentos} intentos")
    return False


def disponible() -> tuple[bool, str]:
    """(listo, detalle) para produccion.verificar(): conecta e inicia sesión en el servidor SMTP."""
    if not smtp_configurado():
        return False, "SMTP_HOST sin configurar: los correos solo quedan en la bandeja de salida"
    try:
        with _conectar() as s:
            s.noop()
        return True, f"SMTP {env('SMTP_HOST')}:{env('SMTP_PORT', '587')} como {env('SMTP_FROM') or env('SMTP_USER')}"
    except Exception as e:
        return False, f"SMTP no disponible ({type(e).__name__})"
