"""Concesionarias (tenants) de la plataforma (TEN-01…05).

La concesionaria de cada petición vive en un `ContextVar`: la fija la API a partir de la dirección del portal del
cliente (`/c/{tenant}`) o de la sesión del personal, y la conversación la lleva como prefijo (`{tenant}:{conversación}`).
Agentes, herramientas y datos la leen de aquí; **nunca** del mensaje ni del modelo (constitución art. 4.2).

Aislamiento por construcción: cada concesionaria tiene sus propias bases (CRM, trazas, buzón, plazos), su colección de
conocimiento y su política (`configs/tenants/<id>.yaml` sobre `configs/policy.yaml`). En AWS equivale a un esquema por
tenant con RLS, IAM y grupos de registros por tenant (docs de despliegue).
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from functools import lru_cache

import yaml

from autoland.config import ROOT

PREDETERMINADO = "autoland-norte"
_actual: contextvars.ContextVar[str] = contextvars.ContextVar("tenant", default=PREDETERMINADO)
DIR = ROOT / "configs" / "tenants"


@lru_cache(maxsize=1)
def registro() -> dict[str, dict]:
    """{id: {nombre, perfil, sedes, politica}} de configs/tenants/*.yaml."""
    out = {}
    for p in sorted(DIR.glob("*.yaml")):
        with open(p, encoding="utf-8") as f:
            out[p.stem] = yaml.safe_load(f) or {}
    return out or {PREDETERMINADO: {"nombre": "Autoland", "sedes": [], "politica": {}}}


def ids() -> list[str]:
    return list(registro())


def valido(tid: str | None) -> bool:
    return bool(tid) and tid in registro()


def actual() -> str:
    return _actual.get()


def fijar(tid: str) -> contextvars.Token:
    if not valido(tid):
        raise ValueError(f"Concesionaria desconocida: {tid!r}")
    return _actual.set(tid)


@contextmanager
def usar(tid: str):
    """`with tenant.usar("motor-andino"):` — todo lo que se ejecute dentro ve solo esa concesionaria."""
    token = fijar(tid)
    try:
        yield tid
    finally:
        _actual.reset(token)


def de_hilo(thread_id: str) -> str:
    """Concesionaria de una conversación `{tenant}:{conversación}` (sin prefijo: la predeterminada)."""
    prefijo = (thread_id or "").split(":", 1)[0]
    return prefijo if ":" in (thread_id or "") and valido(prefijo) else PREDETERMINADO


def hilo(tid: str, conversacion: str) -> str:
    return conversacion if conversacion.startswith(f"{tid}:") else f"{tid}:{conversacion}"


def info(tid: str | None = None) -> dict:
    return registro().get(tid or actual(), {})


def nombre(tid: str | None = None) -> str:
    return info(tid).get("nombre", tid or actual())


def sedes(tid: str | None = None) -> list[str]:
    return list(info(tid).get("sedes") or [])


def archivo(base: str, tid: str | None = None) -> str:
    """Nombre del archivo de datos de la concesionaria (la predeterminada conserva el nombre histórico)."""
    tid = tid or actual()
    if tid == PREDETERMINADO:
        return base
    raiz, ext = base.rsplit(".", 1)
    return f"{raiz}_{tid}.{ext}"


def _fusion(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in (extra or {}).items():
        out[k] = _fusion(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def politica_de(base: dict, tid: str) -> dict:
    return _fusion(base, info(tid).get("politica") or {})
