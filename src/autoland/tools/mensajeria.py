"""mcp-mensajeria: WhatsApp y Gmail (acuses, propuestas, avisos).

En local el "envío" es el propio chat: el mensaje se devuelve a la interfaz y se registra
en la bandeja de salida. Reintenta 3 veces con espera (5 min en producción); si sigue
fallando, alerta al asesor/analista. MENSAJERIA_FALLA=1 simula la caída del canal.
"""
from __future__ import annotations

import json
import time
from datetime import datetime

from autoland.config import env, policy, settings
from autoland.tools import crm


class CanalNoDisponible(Exception):
    pass


def _transport(canal: str, texto: str) -> None:
    if env("MENSAJERIA_FALLA", "0") == "1":
        raise CanalNoDisponible(f"Canal {canal} no responde")
    # Aquí iría la API real de WhatsApp Business / Gmail.


def enviar(canal: str, destinatario: str, texto: str, alertar_a: str = "asesor") -> bool:
    intentos = policy()["reintentos_mensajes"]["intentos"]
    for i in range(1, intentos + 1):
        try:
            _transport(canal, texto)
            with open(settings.runtime_dir / "outbox.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "canal": canal,
                                    "para": destinatario, "texto": texto}, ensure_ascii=False) + "\n")
            return True
        except CanalNoDisponible:
            if i < intentos:
                time.sleep(settings.retry_wait_seconds)
    crm.alerta(alertar_a, f"No se pudo enviar por {canal} a {destinatario} tras {intentos} intentos")
    return False
