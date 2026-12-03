"""mcp-entidades: cliente HTTP del servicio de entidades financieras (INT-02).

Autoland no decide por la entidad: le envía el expediente a su API (`servicio_entidades`, otro proceso y puerto) y
recibe la respuesta, al instante (motor automático de la entidad) o más tarde por webhook cuando un evaluador decide
en el portal. Variables:
  ENTIDADES_URL    URL del servicio (por defecto http://127.0.0.1:8100). «inproc» = el mismo servicio dentro del
                   proceso, solo para las pruebas automáticas.
  ENTIDADES_TOKEN  secreto compartido con el servicio (encabezado X-Token). En producción es obligatorio.
  AUTOLAND_URL     URL pública de esta API, para el webhook (por defecto http://127.0.0.1:8000).
ENTIDAD_API_FALLA=1 simula la caída de la API (solo pruebas: dispara los reintentos de A7).
"""
from __future__ import annotations

from autoland import tenant
from autoland.config import env


class ErrorEnvio(Exception):
    pass


def url() -> str:
    return env("ENTIDADES_URL", "http://127.0.0.1:8100").rstrip("/")


def token() -> str:
    return env("ENTIDADES_TOKEN", "desarrollo-local")


def _cliente():
    if url() == "inproc":
        from fastapi.testclient import TestClient

        from servicio_entidades.app import app

        return TestClient(app)
    import httpx

    return httpx.Client(base_url=url(), timeout=15)


def _carga(expediente: dict) -> dict:
    """Solo lo que la entidad necesita para evaluar (minimización de datos, Ley 29733)."""
    campos = ("dni", "nombre", "modelo", "monto_financiar", "plazo_meses", "ingreso_mensual", "cuota_inicial")
    docs = {t: {k: v for k, v in d.items() if k in ("tipo", "dni", "ingreso_neto")}
            for t, d in (expediente.get("documentos_validados") or {}).items()}
    return {**{k: expediente.get(k) for k in campos}, "documentos": docs}


def enviar_expediente(entidad: str, expediente: dict) -> str:
    """Envía el expediente; devuelve el acuse (ACK) de la entidad. ErrorEnvio si la API no responde bien."""
    if env("ENTIDAD_API_FALLA", "0") == "1":
        raise ErrorEnvio(f"La API de {entidad} devolvió 503")
    callback = env("AUTOLAND_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/entidades/respuesta"
    try:
        with _cliente() as c:
            r = c.post("/api/expedientes", headers={"X-Token": token()},
                       json={"entidad": entidad, "tenant": tenant.actual(), "expediente_id": expediente["id"],
                             "callback_url": callback,
                             "datos": _carga(expediente)})
    except Exception as e:  # servicio caído o inalcanzable
        raise ErrorEnvio(f"{entidad}: {type(e).__name__}") from e
    if r.status_code != 200:
        raise ErrorEnvio(f"La API de {entidad} devolvió {r.status_code}")
    return r.json()["ack"]


def consultar_respuesta(entidad: str, expediente: dict) -> dict | None:
    """Respuesta de la entidad para el acuse del expediente; None si todavía no decide (o no se pudo consultar)."""
    ack = expediente.get("ack")
    if not ack:
        return None
    try:
        with _cliente() as c:
            r = c.get(f"/api/expedientes/{ack}", headers={"X-Token": token()})
        r.raise_for_status()
        d = r.json()
    except Exception:
        return None  # se reintenta al llegar el webhook, al escribir el cliente o al vencer el plazo
    if d.get("estado") != "decidido":
        return None
    return {k: d[k] for k in ("resultado", "detalle", "documento", "cuota", "tasa_anual") if k in d}


def disponible() -> tuple[bool, str]:
    """(listo, detalle) para produccion.verificar()."""
    try:
        with _cliente() as c:
            r = c.get("/health")
        r.raise_for_status()
        return True, f"servicio de entidades en {url()} ({len(r.json().get('entidades', []))} entidades)"
    except Exception as e:
        return False, f"servicio de entidades no responde en {url()} ({type(e).__name__})"
