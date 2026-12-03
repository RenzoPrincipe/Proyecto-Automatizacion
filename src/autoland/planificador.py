"""Planificador de plazos reales (INT-05): reanuda las esperas al vencer sus plazos con la hora real.

Cada espera con plazo (propuesta al cliente, jefe de ventas, documento adicional, respuesta de la entidad) queda
registrada con su hora de inicio. Un hilo en segundo plano revisa cada `[plazos.intervalo_s]` segundos y, cuando el
tiempo transcurrido cruza el siguiente umbral de la política (p. ej. 12 h → recordatorio, 24 h → vencimiento), reanuda
el hilo con las horas que faltaban, igual que `/avanzar` (que queda solo para las pruebas). Los nodos del BPMN no
cambian: deciden con las horas acumuladas.

`[plazos.escala]` acelera el reloj para la demo (60 = una hora del negocio pasa en un minuto real); en producción es 1.
En AWS este planificador se reemplaza por EventBridge Scheduler (una regla por vencimiento).
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time

from autoland.config import env, policy, settings

log = logging.getLogger(__name__)
_lock = threading.RLock()
_cache: dict[str, sqlite3.Connection] = {}
_hilo: threading.Thread | None = None
_parar = threading.Event()


def umbrales(tipo: str) -> list[float]:
    """Horas (del negocio) en las que una espera de este tipo debe reanudarse; [] = la espera no tiene plazo."""
    r, c = policy()["reserva"], policy()["credito"]
    return {"respuesta_propuesta": [r["recordatorio_cliente_h"], r["plazo_respuesta_h"]],
            "hitl_descuento": [r["recordatorio_jefe_h"]],
            "documento_adicional": [c["espera_documento_dias"] * 24],
            "espera_entidad": [c["espera_entidad_dias"] * 24]}.get(tipo, [])


def escala() -> float:
    return float(env("PLAZOS_ESCALA", str(policy().get("plazos", {}).get("escala", 1))))


def _db() -> sqlite3.Connection:
    from autoland import tenant

    ruta = str(settings.runtime_dir / tenant.archivo("planificador.sqlite"))
    with _lock:
        if ruta not in _cache:
            settings.runtime_dir.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
            con.row_factory = sqlite3.Row
            con.execute("CREATE TABLE IF NOT EXISTS plazos (thread_id TEXT PRIMARY KEY, tipo TEXT, inicio REAL, "
                        "horas_base REAL, vistas REAL)")
            _cache[ruta] = con
        return _cache[ruta]


def registrar(thread_id: str, ahora: float | None = None) -> None:
    """Sincroniza el plazo del hilo con su espera actual (se llama al terminar cada turno y cada reanudación)."""
    from autoland.chat import _pendiente

    ahora = ahora if ahora is not None else time.time()
    pend = _pendiente(thread_id) or {}
    tipo, horas = pend.get("tipo"), float(pend.get("horas") or 0)
    with _lock:
        fila = _db().execute("SELECT * FROM plazos WHERE thread_id=?", (thread_id,)).fetchone()
        if not umbrales(tipo or ""):
            _db().execute("DELETE FROM plazos WHERE thread_id=?", (thread_id,))
        elif fila is None or fila["tipo"] != tipo or horas < fila["vistas"]:  # espera nueva: el reloj empieza ahora
            _db().execute("INSERT OR REPLACE INTO plazos VALUES (?,?,?,?,?)", (thread_id, tipo, ahora, horas, horas))
        else:
            _db().execute("UPDATE plazos SET vistas=? WHERE thread_id=?", (horas, thread_id))


def pendientes() -> list[dict]:
    with _lock:
        return [dict(r) for r in _db().execute("SELECT * FROM plazos").fetchall()]


def revisar(ahora: float | None = None) -> int:
    """Revisa los plazos de TODAS las concesionarias (cada una en su base y con su política). Devuelve cuántos reanudó."""
    from autoland import tenant

    n = 0
    for tid in tenant.ids():
        with tenant.usar(tid):
            n += _revisar_tenant(ahora)
    return n


def _revisar_tenant(ahora: float | None = None) -> int:
    """Reanuda los hilos de la concesionaria actual cuyo plazo cruzó el siguiente umbral."""
    from autoland.chat import _pendiente, reanudar

    ahora = ahora if ahora is not None else time.time()
    n = 0
    for p in pendientes():
        if ((_pendiente(p["thread_id"]) or {}).get("tipo")) != p["tipo"]:  # la espera cambió (p. ej. el jefe ya decidió)
            registrar(p["thread_id"], ahora)
            continue
        transcurridas = p["horas_base"] + (ahora - p["inicio"]) / 3600 * escala()
        siguientes = [u for u in umbrales(p["tipo"]) if u > p["vistas"]]
        if not siguientes or transcurridas < siguientes[0]:
            continue
        horas = siguientes[0] - p["vistas"]
        log.info("Plazo cumplido en %s (%s, %.1f h)", p["thread_id"], p["tipo"], siguientes[0])
        reanudar(p["thread_id"], f"plazo {p['tipo']} {siguientes[0]:g} h", horas=horas)
        registrar(p["thread_id"], ahora)
        n += 1
    return n


def iniciar() -> None:
    """Arranca el hilo en segundo plano (lo llama la API al iniciar)."""
    global _hilo
    if _hilo and _hilo.is_alive():
        return
    _parar.clear()
    intervalo = float(policy().get("plazos", {}).get("intervalo_s", 30))

    def _bucle():
        while not _parar.wait(intervalo):
            try:
                revisar()
            except Exception:  # el planificador nunca se cae; queda en el log
                log.exception("Error al revisar los plazos")

    _hilo = threading.Thread(target=_bucle, name="planificador_plazos", daemon=True)
    _hilo.start()
    log.info("Planificador de plazos activo (cada %.0f s, escala ×%g)", intervalo, escala())


def detener() -> None:
    _parar.set()


def activo() -> bool:
    return bool(_hilo and _hilo.is_alive())

