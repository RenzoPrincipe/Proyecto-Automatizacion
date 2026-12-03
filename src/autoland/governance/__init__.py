"""GOBIERNO: repositorio de trazas y evidencia, idempotencia, control por rol y feedback de calibración.

Todo queda en data/runtime/trazas.sqlite (con datos personales enmascarados). Si LangSmith está
configurado (LANGSMITH_TRACING=true + LANGSMITH_API_KEY), LangGraph envía además las trazas por
ejecución y aquí se registra el feedback humano como etiqueta en LangSmith.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime

from autoland.config import env, env_bool, settings
from autoland.knowledge.pii import enmascarar

log = logging.getLogger(__name__)
_DBS: dict = {}  # una base de trazas por concesionaria
_LOCK = threading.RLock()


class _Locked:
    def __init__(self, db):
        self._db = db

    def execute(self, sql, args=()):
        with _LOCK:
            cur = self._db.execute(sql, args)
            filas = cur.fetchall()
            return type("R", (), {"description": cur.description, "fetchall": lambda self_: filas})()


def _db() -> "_Locked":
    from autoland import tenant

    clave = str(settings.runtime_dir / tenant.archivo("trazas.sqlite"))
    with _LOCK:
        if clave in _DBS:
            return _DBS[clave]
        db = sqlite3.connect(clave, check_same_thread=False, isolation_level=None)
        db.executescript("""
        CREATE TABLE IF NOT EXISTS trazas (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, thread_id TEXT, proceso TEXT,
            nodo TEXT, agente TEXT, evento TEXT, datos TEXT);
        CREATE TABLE IF NOT EXISTS decisiones (id TEXT PRIMARY KEY, ts TEXT, thread_id TEXT, tipo TEXT, opcion TEXT,
            p REAL, ruta TEXT, backend TEXT, distribucion TEXT, evidencia TEXT);
        CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, decision_id TEXT, tipo TEXT,
            p REAL, opcion_modelo TEXT, etiqueta_humana TEXT, rol TEXT, acierto INT);
        """)
        _DBS[clave] = _Locked(db)
        return _DBS[clave]


def _ts() -> str:
    return datetime.now().isoformat(timespec="seconds")


def trazar(thread_id: str, proceso: str, nodo: str, agente: str, evento: str, datos: dict | None = None) -> None:
    payload = enmascarar(json.dumps(datos or {}, ensure_ascii=False, default=str))
    _db().execute("INSERT INTO trazas (ts, thread_id, proceso, nodo, agente, evento, datos) VALUES (?,?,?,?,?,?,?)",
                  (_ts(), thread_id, proceso, nodo, agente, evento, payload))


def registrar_decision(thread_id: str, d) -> str:
    did = uuid.uuid4().hex[:10]
    _db().execute("INSERT INTO decisiones VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (did, _ts(), thread_id, d.tipo, json.dumps(d.opcion, default=str), d.p, d.ruta, d.backend,
                   json.dumps(d.distribucion), enmascarar(json.dumps(d.evidencia, ensure_ascii=False, default=str))))
    return did


def registrar_feedback(decision_id: str | None, tipo: str, p: float, opcion_modelo, etiqueta_humana, rol: str,
                       run_id: str | None = None) -> None:
    """Cada decisión humana es una etiqueta para el bucle de calibración (scripts/calibrate.py)."""
    acierto = int(str(opcion_modelo) == str(etiqueta_humana))
    _db().execute("INSERT INTO feedback (ts, decision_id, tipo, p, opcion_modelo, etiqueta_humana, rol, acierto) "
                  "VALUES (?,?,?,?,?,?,?,?)", (_ts(), decision_id, tipo, p, str(opcion_modelo), str(etiqueta_humana), rol, acierto))
    if run_id and env_bool("LANGSMITH_TRACING") and env("LANGSMITH_API_KEY"):
        try:
            from langsmith import Client

            Client().create_feedback(run_id=run_id, key=f"hitl_{tipo}", score=acierto, comment=f"{rol}: {etiqueta_humana}")
        except Exception as e:  # pragma: no cover
            log.debug("LangSmith feedback omitido: %s", e)


def trazas_de(thread_id: str, limite: int = 50) -> list[dict]:
    cur = _db().execute("SELECT ts, proceso, nodo, agente, evento FROM trazas WHERE thread_id=? ORDER BY id DESC LIMIT ?",
                        (thread_id, limite))
    return [dict(zip([c[0] for c in cur.description], r)) for r in cur.fetchall()]


def consulta(sql: str, args: tuple = ()) -> list[dict]:
    cur = _db().execute(sql, args)
    return [dict(zip([c[0] for c in cur.description], r)) for r in cur.fetchall()]


def clave_idempotencia(dni: str, modelo: str, monto: float, plazo: int) -> str:
    base = f"{dni}|{(modelo or '').lower()}|{round(float(monto or 0))}|{plazo}"
    return hashlib.sha256(base.encode()).hexdigest()[:24]
