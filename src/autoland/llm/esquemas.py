"""Esquemas Pydantic de las salidas del LLM (salida estructurada, S09).

El modelo devuelve un objeto tipado, no texto libre. Los esquemas son TOLERANTES: un campo
inválido se descarta (queda en None) en lugar de invalidar toda la respuesta; así la capa de
reglas completa lo que falte ("el LLM propone, las reglas validan"). Las claves coinciden con
las que piden los prompts de entrenamiento (prompts.py), por lo que el formato no cambia.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator


def _a_numero(v):
    """'S/ 5,680.00' -> 5680.0 · '20000' -> 20000.0 · otros tipos se dejan para que Pydantic los valide."""
    if isinstance(v, str):
        s = re.sub(r"[^\d,\.]", "", v)
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
            s = s.replace(",", "")
        return s.replace(",", ".") or None
    return v


Numero = Annotated[float | None, BeforeValidator(_a_numero)]


class Tolerante(BaseModel):
    """Si un campo no valida, se descarta ese campo y se conserva el resto."""
    model_config = ConfigDict(extra="ignore")

    @model_validator(mode="wrap")
    @classmethod
    def _tolerante(cls, data, handler):
        try:
            return handler(data)
        except ValidationError as e:
            if not isinstance(data, dict):
                raise
            malos = {err["loc"][0] for err in e.errors() if err.get("loc")}
            return handler({k: v for k, v in data.items() if k not in malos})


class ConsultaReserva(Tolerante):
    """Consulta de reserva (AG-01, tarea extraer_consulta)."""
    modelo: str | None = Field(None, description="Modelo del catálogo de Autoland")
    sede: str | None = Field(None, description="Trujillo, Chiclayo, Piura o Lima")
    descuento_pct: Numero = Field(None, ge=0, le=100, description="Descuento solicitado en %")
    canal: Literal["whatsapp", "llamada", "visita"] | None = None
    condicion: Literal["nuevo", "seminuevo"] | None = None


class SolicitudCredito(Tolerante):
    """Solicitud de crédito vehicular (AG-02, tarea extraer_solicitud)."""
    nombre: str | None = None
    dni: str | None = Field(None, pattern=r"^\d{8,9}$")  # DNI (8) o carné de extranjería (9)
    ingreso_mensual: Numero = Field(None, gt=0)
    modelo: str | None = None
    cuota_inicial: Numero = Field(None, ge=0)
    plazo_meses: int | None = Field(None, ge=1, le=120)
    documentos: list[str] = Field(default_factory=list, description="Nombres de archivo mencionados")


class DocumentoExtraido(Tolerante):
    """Campos de un DNI o de una boleta de pago (A5, tarea extraer_documento)."""
    tipo: Literal["dni", "boleta", "desconocido"] | None = None
    dni: str | None = Field(None, pattern=r"^\d{8,9}$")
    nombres: str | None = None
    apellidos: str | None = None
    empleador: str | None = None
    ingreso_bruto: Numero = Field(None, ge=0)
    ingreso_neto: Numero = Field(None, ge=0)
    fecha_ingreso: str | None = Field(None, pattern=r"^\d{2}/\d{2}/\d{4}$")


class AlternativaPropuesta(Tolerante):
    """Vehículo alternativo propuesto (A3, tarea alternativa)."""
    vin: str | None = None
    modelo: str | None = None
    motivo: str | None = None


class EntidadPropuesta(Tolerante):
    """Entidad financiera propuesta (A6, tarea entidad)."""
    entidad: str | None = None
    motivo: str | None = None
    confianza: float | None = Field(None, ge=0, le=1)


class PlanSupervisor(Tolerante):
    """Plan propuesto por el supervisor LLM: qué especialistas necesita el mensaje y en qué orden."""
    tareas: list[Literal["reserva", "credito", "otro"]] | None = Field(None, description="Tareas en orden de ejecución")
    razon: str | None = None


class Veredicto(Tolerante):
    """Veredicto del juez LLM (evaluación LLM-as-judge, scripts/eval_langsmith.py)."""
    puntaje: float | None = Field(None, ge=0, le=1)
    razon: str | None = None
