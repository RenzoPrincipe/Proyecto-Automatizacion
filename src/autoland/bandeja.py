"""Bandeja de esperas (DEM-01): qué trámites esperan a una persona del personal y quién puede atenderlos.

Cada vez que un hilo termina un turno o se reanuda, `registrar()` sincroniza su espera: si espera a un rol del
personal (descuento, disponibilidad, alternativa, datos, entidad), queda en la bandeja con un resumen sin datos
personales; si ya no espera, sale. Una base por concesionaria, como el resto de los datos.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime

from autoland.config import settings
from autoland.knowledge.pii import enmascarar

_lock = threading.RLock()
_cache: dict[str, sqlite3.Connection] = {}


def _db() -> sqlite3.Connection:
    from autoland import tenant

    ruta = str(settings.runtime_dir / tenant.archivo("bandeja.sqlite"))
    with _lock:
        if ruta not in _cache:
            settings.runtime_dir.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
            con.row_factory = sqlite3.Row
            con.execute("CREATE TABLE IF NOT EXISTS esperas (thread_id TEXT PRIMARY KEY, tipo TEXT, descripcion TEXT, "
                        "roles TEXT, resumen TEXT, desde TEXT)")
            _cache[ruta] = con
        return _cache[ruta]


def _resumen(v: dict) -> str:
    """Lo que el personal necesita para decidir, sin DNI ni nombres (Ley 29733)."""
    partes = []
    c, r = v.get("consulta") or {}, v.get("reserva") or {}
    if c.get("modelo"):
        partes.append(f"Reserva: {c['modelo']} en {c.get('sede') or 'sede por definir'}"
                      + (f", descuento pedido {c['descuento_pct']:g} %" if c.get("descuento_pct") else ""))
    if (veh := r.get("vehiculo")):
        partes.append(f"Unidad {veh['vin']} ({veh['condicion']}, {veh['color']}, {veh['sede']})")
    if r.get("precio_final"):
        partes.append(f"precio US$ {int(r['precio_final']):,}")
    e = v.get("expediente") or v.get("solicitud") or {}
    if e.get("modelo") and not c.get("modelo"):
        partes.append(f"Crédito: {e['modelo']}" + (f", financia S/ {float(e['monto_financiar']):,.0f}" if e.get("monto_financiar") else "")
                      + (f" a {e['plazo_meses']} meses" if e.get("plazo_meses") else ""))
    if e.get("entidad_propuesta"):
        partes.append(f"A6 propone {e['entidad_propuesta']}: {e.get('motivo_entidad', '')}")
    if e.get("ingreso_mensual"):
        partes.append(f"ingreso declarado S/ {float(e['ingreso_mensual']):,.0f}")
    return enmascarar(" · ".join(partes))


def registrar(thread_id: str, espera: dict | None, valores: dict) -> None:
    todos = (espera or {}).get("roles") or []
    roles = [x for x in todos if x not in ("cliente", "sistema")]
    with _lock:
        if not roles or "cliente" in todos:  # sin espera, o la responde el cliente (o la entidad): no es del personal
            _db().execute("DELETE FROM esperas WHERE thread_id=?", (thread_id,))
            return
        previa = _db().execute("SELECT desde, tipo FROM esperas WHERE thread_id=?", (thread_id,)).fetchone()
        desde = previa["desde"] if previa and previa["tipo"] == espera.get("tipo") else datetime.now().isoformat(timespec="seconds")
        _db().execute("INSERT OR REPLACE INTO esperas VALUES (?,?,?,?,?,?)",
                      (thread_id, espera.get("tipo"), espera.get("descripcion"), json.dumps(roles),
                       _resumen(valores), desde))


def pendientes(rol: str | None = None) -> list[dict]:
    with _lock:
        filas = [dict(f) for f in _db().execute("SELECT * FROM esperas ORDER BY desde").fetchall()]
    for f in filas:
        f["roles"] = json.loads(f["roles"])
    return [f for f in filas if rol is None or rol in f["roles"] or rol == "admin"]


def es_pendiente(thread_id: str) -> dict | None:
    return next((f for f in pendientes() if f["thread_id"] == thread_id), None)
