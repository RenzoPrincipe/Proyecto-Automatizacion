"""Buzón de mensajes asíncronos por conversación.

Lo que el sistema dice SIN que el cliente haya escrito (la entidad respondió por webhook, venció un plazo, llegó un
recordatorio) se guarda aquí y la interfaz lo recoge por sondeo (`GET /api/buzon/{thread_id}?desde=…`).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime

from autoland.config import settings

_lock = threading.RLock()
_cache: dict[str, sqlite3.Connection] = {}


def _db() -> sqlite3.Connection:
    from autoland import tenant

    ruta = str(settings.runtime_dir / tenant.archivo("buzon.sqlite"))
    with _lock:
        if ruta not in _cache:
            settings.runtime_dir.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
            con.execute("CREATE TABLE IF NOT EXISTS mensajes (id INTEGER PRIMARY KEY AUTOINCREMENT, thread_id TEXT, "
                        "ts TEXT, mensaje TEXT)")
            _cache[ruta] = con
        return _cache[ruta]


def guardar(thread_id: str, mensajes: list[dict]) -> None:
    ts = datetime.now().isoformat(timespec="seconds")
    with _lock:
        for msg in mensajes:
            _db().execute("INSERT INTO mensajes (thread_id, ts, mensaje) VALUES (?,?,?)",
                          (thread_id, ts, json.dumps(msg, ensure_ascii=False, default=str)))


def desde(thread_id: str, ultimo: int = 0) -> list[dict]:
    """Mensajes con id > ultimo: [{id, ts, ...mensaje}]."""
    with _lock:
        filas = _db().execute("SELECT id, ts, mensaje FROM mensajes WHERE thread_id=? AND id>? ORDER BY id",
                              (thread_id, ultimo)).fetchall()
    return [{"id": i, "ts": ts, **json.loads(m)} for i, ts, m in filas]


def ultimo_id(thread_id: str) -> int:
    with _lock:
        r = _db().execute("SELECT MAX(id) FROM mensajes WHERE thread_id=?", (thread_id,)).fetchone()
    return r[0] or 0
