"""mcp-entidades: API de las entidades financieras (envío y respuesta). Simulada en local.

La respuesta sigue los criterios de cada entidad (data/seed/entidades.csv):
- falta la boleta (comprobante de ingresos)  -> "falta_documento"
- cuota/ingreso por encima del máximo         -> "rechazada"
- entidad marcada como lenta (responde=0)     -> None (sin respuesta: corre el temporizador de 10 días)
- en otro caso                                -> "aprobada"
ENTIDAD_API_FALLA=1 simula la caída de la API (dispara los reintentos de A7).
"""
from __future__ import annotations

import uuid

from autoland.config import env
from autoland.decision.politica import cuota_mensual
from autoland.tools import crm


class ErrorEnvio(Exception):
    pass


def enviar_expediente(entidad: str, expediente: dict) -> str:
    if env("ENTIDAD_API_FALLA", "0") == "1":
        raise ErrorEnvio(f"La API de {entidad} devolvió 503")
    return "ACK-" + uuid.uuid4().hex[:8].upper()


def consultar_respuesta(entidad: str, expediente: dict) -> dict | None:
    crit = next((e for e in crm.entidades() if e["entidad"] == entidad), None)
    if crit is None:
        return {"resultado": "rechazada", "detalle": "Entidad desconocida"}
    if not crit["responde"]:
        return None
    docs = expediente.get("documentos_validados", {})
    if "boleta" not in docs:
        return {"resultado": "falta_documento", "documento": "boleta de pago o comprobante de ingresos",
                "detalle": "Se requiere sustento de ingresos"}
    ingreso = float(docs["boleta"].get("ingreso_neto") or expediente.get("ingreso_mensual") or 0)
    cuota = cuota_mensual(float(expediente["monto_financiar"]), float(crit["tasa_anual"]), int(expediente["plazo_meses"]))
    if ingreso <= 0 or cuota / ingreso > float(crit["ratio_cuota_max"]):
        return {"resultado": "rechazada", "detalle": f"Capacidad de pago insuficiente (cuota S/ {cuota:,.0f})"}
    return {"resultado": "aprobada", "tasa_anual": crit["tasa_anual"], "cuota": round(cuota, 2),
            "detalle": f"Aprobado a {crit['tasa_anual']}% anual"}
