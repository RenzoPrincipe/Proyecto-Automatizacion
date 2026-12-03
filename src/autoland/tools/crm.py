"""mcp-crm: inventario, reservas y expedientes (lectura y escritura).

En el prototipo el CRM de Autoland "es" una hoja de Google Sheets: aquí se simula con
SQLite cargado desde data/seed/*.csv (mismas columnas). SQLite además da el bloqueo
atómico que una hoja de cálculo no garantiza. scripts/export_gsheets.py publica las tablas
en Google Sheets si se configura GSHEETS_SPREADSHEET_ID.
"""
from __future__ import annotations

import csv
import json
import sqlite3
import threading
import uuid
from datetime import datetime

from autoland import tenant
from autoland.config import ROOT, settings

_lock = threading.RLock()  # una conexión compartida por los subagentes paralelos: acceso serializado
_DBS: dict[str, "_Locked"] = {}  # una base por concesionaria (aislamiento por construcción, TEN-01/04)

SCHEMA = """
CREATE TABLE IF NOT EXISTS inventario (vin TEXT PRIMARY KEY, modelo TEXT, marca TEXT, segmento TEXT, anio INT,
    condicion TEXT, color TEXT, sede TEXT, estado TEXT, reservado_por TEXT, bloqueado_en TEXT);
CREATE TABLE IF NOT EXISTS precios (modelo TEXT, condicion TEXT, precio_usd REAL, precio_pen REAL);
CREATE TABLE IF NOT EXISTS entidades (entidad TEXT PRIMARY KEY, ingreso_min REAL, ratio_cuota_max REAL,
    tasa_anual REAL, plazo_max INT, monto_max REAL, responde INT);
CREATE TABLE IF NOT EXISTS consultas (id TEXT PRIMARY KEY, thread_id TEXT, modelo TEXT, sede TEXT, descuento_pct REAL,
    canal TEXT, estado TEXT, vin TEXT, precio_final REAL, creado TEXT, actualizado TEXT);
CREATE TABLE IF NOT EXISTS expedientes (id TEXT PRIMARY KEY, clave TEXT UNIQUE, thread_id TEXT, dni TEXT, nombre TEXT,
    modelo TEXT, vin TEXT, monto_financiar REAL, plazo_meses INT, entidad TEXT, estado TEXT, datos TEXT,
    creado TEXT, actualizado TEXT);
CREATE TABLE IF NOT EXISTS alertas (id INTEGER PRIMARY KEY AUTOINCREMENT, destino TEXT, texto TEXT, creado TEXT);
CREATE TABLE IF NOT EXISTS contactos (thread_id TEXT PRIMARY KEY, correo TEXT, actualizado TEXT);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class _Locked:
    """Envuelve la conexión: cada execute/executescript se serializa con el candado."""

    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def execute(self, sql: str, args: tuple = ()):
        with _lock:
            cur = self._db.execute(sql, args)
            return _Res(cur.fetchall(), cur.rowcount, cur.description)

    def close(self):
        self._db.close()


class _Res:
    def __init__(self, filas, rowcount, description):
        self._filas, self.rowcount, self.description = filas, rowcount, description

    def fetchall(self):
        return self._filas

    def fetchone(self):
        return self._filas[0] if self._filas else None


def _ruta() -> "Path":
    return settings.runtime_dir / tenant.archivo("crm.sqlite")


def conn() -> "_Locked":
    """Conexión al CRM de la concesionaria actual (tenant del contexto, nunca del mensaje)."""
    clave = str(_ruta())
    with _lock:
        if clave not in _DBS:
            db = sqlite3.connect(clave, check_same_thread=False, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            if db.execute("SELECT COUNT(*) FROM inventario").fetchone()[0] == 0:
                _seed(db)
            _DBS[clave] = _Locked(db)
        return _DBS[clave]


def _seed(db: sqlite3.Connection) -> None:
    t = tenant.actual()
    seed = ROOT / "data" / "seed" if t == tenant.PREDETERMINADO else ROOT / "data" / "seed" / "tenants" / t
    with open(seed / "inventario.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            db.execute("INSERT INTO inventario VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)",
                       (r["vin"], r["modelo"], r["marca"], r["segmento"], int(r["anio"]), r["condicion"],
                        r["color"], r["sede"], r["estado"]))
    with open(seed / "precios.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            db.execute("INSERT INTO precios VALUES (?,?,?,?)",
                       (r["modelo"], r["condicion"], float(r["precio_usd"]), float(r["precio_pen"])))
    with open(seed / "entidades.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            db.execute("INSERT INTO entidades VALUES (?,?,?,?,?,?,?)",
                       (r["entidad"], float(r["ingreso_min"]), float(r["ratio_cuota_max"]), float(r["tasa_anual"]),
                        int(r["plazo_max"]), float(r["monto_max"]), 1 if r["responde"] == "True" else 0))


def reset() -> None:
    """Reinicia el CRM a la semilla (útil en pruebas: comando /reiniciar en el chat)."""
    clave = str(_ruta())
    with _lock:
        if clave in _DBS:
            _DBS.pop(clave).close()
        _ruta().unlink(missing_ok=True)
    conn()


def _rows(sql: str, args: tuple = ()) -> list[dict]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


# ---------------- Contacto del cliente (correo para la mensajería real) ----------------
def guardar_correo(thread_id: str, correo: str) -> None:
    conn().execute("INSERT OR REPLACE INTO contactos VALUES (?,?,?)", (thread_id, correo.strip().lower(), _now()))


def correo_de(thread_id: str) -> str | None:
    r = _rows("SELECT correo FROM contactos WHERE thread_id=?", (thread_id,))
    return r[0]["correo"] if r else None


# ---------------- Inventario ----------------
def disponibilidad(modelo: str, sede: str, condicion: str | None = None) -> list[dict]:
    sql = "SELECT * FROM inventario WHERE lower(modelo)=lower(?) AND sede=? AND estado='disponible'"
    args: tuple = (modelo, sede)
    if condicion:
        sql += " AND condicion=?"
        args += (condicion,)
    return _rows(sql, args)


def inventario_disponible(segmento: str | None = None) -> list[dict]:
    if segmento:
        return _rows("SELECT * FROM inventario WHERE estado='disponible' AND segmento=?", (segmento,))
    return _rows("SELECT * FROM inventario WHERE estado='disponible'")


def vehiculo_disponible(modelo: str, sede: str | None = None, condicion: str | None = None) -> dict | None:
    """Una unidad disponible del modelo: primero en la sede pedida; si no hay, la de otra sede (CRE-12)."""
    sql, args = "SELECT * FROM inventario WHERE lower(modelo)=lower(?) AND estado='disponible'", (modelo,)
    if condicion:
        sql, args = sql + " AND condicion=?", args + (condicion,)
    filas = _rows(sql + " ORDER BY anio DESC, vin", args)
    return next((v for v in filas if sede and v["sede"] == sede), filas[0] if filas else None)


def condiciones_disponibles(modelo: str) -> list[str]:
    """Condiciones (nuevo / seminuevo) con al menos una unidad disponible del modelo."""
    return [r["condicion"] for r in _rows("SELECT DISTINCT condicion FROM inventario WHERE lower(modelo)=lower(?) "
                                          "AND estado='disponible' ORDER BY condicion", (modelo,))]


def vehiculo(vin: str) -> dict | None:
    r = _rows("SELECT * FROM inventario WHERE vin=?", (vin,))
    return r[0] if r else None


def precio(modelo: str, condicion: str = "nuevo") -> dict | None:
    r = _rows("SELECT * FROM precios WHERE lower(modelo)=lower(?) AND condicion=?", (modelo, condicion))
    return r[0] if r else None


def bloquear(vin: str, consulta_id: str) -> bool:
    """Bloqueo atómico: solo uno gana aunque dos clientes reserven a la vez."""
    with _lock:
        cur = conn().execute(
            "UPDATE inventario SET estado='bloqueado', reservado_por=?, bloqueado_en=? WHERE vin=? AND estado='disponible'",
            (consulta_id, _now(), vin))
        return cur.rowcount == 1


def liberar(vin: str) -> None:
    conn().execute("UPDATE inventario SET estado='disponible', reservado_por=NULL, bloqueado_en=NULL WHERE vin=?", (vin,))


def cancelar_de_hilo(thread_id: str) -> int:
    """Cliente cancela o reinicia la conversación: libera los vehículos que sus consultas abiertas tenían bloqueados y
    marca esas consultas como canceladas (las confirmadas no se tocan). Devuelve cuántos vehículos liberó."""
    abiertas = [r["id"] for r in _rows("SELECT id FROM consultas WHERE thread_id=? AND estado NOT IN "
                                       "('confirmada', 'cancelada', 'liberada', 'cerrada_reservado_por_otro')",
                                       (thread_id,))]
    n = 0
    for cid in abiertas:
        for v in _rows("SELECT vin FROM inventario WHERE reservado_por=? AND estado='bloqueado'", (cid,)):
            liberar(v["vin"])
            n += 1
        actualizar_consulta(cid, estado="cancelada")
    return n


def marcar_reservado(vin: str) -> None:
    conn().execute("UPDATE inventario SET estado='reservado' WHERE vin=?", (vin,))


# ---------------- Consultas de reserva ----------------
def registrar_consulta(thread_id: str, c: dict) -> str:
    cid = "RS-" + uuid.uuid4().hex[:6].upper()
    conn().execute("INSERT INTO consultas VALUES (?,?,?,?,?,?,?,NULL,NULL,?,?)",
                   (cid, thread_id, c.get("modelo"), c.get("sede"), c.get("descuento_pct") or 0,
                    c.get("canal"), "registrada", _now(), _now()))
    return cid


def actualizar_consulta(cid: str, **campos) -> None:
    sets = ", ".join(f"{k}=?" for k in campos) + ", actualizado=?"
    conn().execute(f"UPDATE consultas SET {sets} WHERE id=?", (*campos.values(), _now(), cid))


# ---------------- Expedientes de crédito ----------------
def buscar_expediente(clave: str) -> dict | None:
    r = _rows("SELECT * FROM expedientes WHERE clave=?", (clave,))
    return r[0] if r else None


def reserva_confirmada(thread_id: str) -> dict | None:
    """La última reserva confirmada de la conversación (A12, A13)."""
    r = _rows("SELECT * FROM consultas WHERE thread_id=? AND estado='confirmada' ORDER BY actualizado DESC LIMIT 1",
              (thread_id,))
    return r[0] if r else None


def expediente_por_id(eid: str) -> dict | None:
    r = _rows("SELECT * FROM expedientes WHERE id=?", (eid,))
    return r[0] if r else None


def registrar_expediente(clave: str, thread_id: str, s: dict) -> str:
    eid = "EX-" + uuid.uuid4().hex[:6].upper()
    conn().execute("INSERT INTO expedientes VALUES (?,?,?,?,?,?,?,?,?,NULL,?,?,?,?)",
                   (eid, clave, thread_id, s.get("dni"), s.get("nombre"), s.get("modelo"), s.get("vin"),
                    s.get("monto_financiar"), s.get("plazo_meses"), "procesando",
                    json.dumps(s, ensure_ascii=False), _now(), _now()))
    return eid


def actualizar_expediente(eid: str, **campos) -> None:
    if "datos" in campos and not isinstance(campos["datos"], str):
        campos["datos"] = json.dumps(campos["datos"], ensure_ascii=False)
    sets = ", ".join(f"{k}=?" for k in campos) + ", actualizado=?"
    conn().execute(f"UPDATE expedientes SET {sets} WHERE id=?", (*campos.values(), _now(), eid))


def entidades() -> list[dict]:
    return _rows("SELECT * FROM entidades")


# ---------------- Alertas y tablero ----------------
def alerta(destino: str, texto: str) -> None:
    conn().execute("INSERT INTO alertas (destino, texto, creado) VALUES (?,?,?)", (destino, texto, _now()))


def resumen() -> dict:
    q = lambda s: _rows(s)  # noqa: E731
    return {
        "consultas": q("SELECT estado, COUNT(*) n FROM consultas GROUP BY estado"),
        "expedientes": q("SELECT estado, COUNT(*) n FROM expedientes GROUP BY estado"),
        "inventario": q("SELECT estado, COUNT(*) n FROM inventario GROUP BY estado"),
        "alertas": q("SELECT destino, texto, creado FROM alertas ORDER BY id DESC LIMIT 5"),
    }
