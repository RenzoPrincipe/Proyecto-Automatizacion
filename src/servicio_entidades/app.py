"""API y portal del evaluador del servicio de entidades financieras (ver __init__.py).

API (la usa Autoland, con el encabezado X-Token):
  POST /api/expedientes                 recibe un expediente -> {ack, estado}
  GET  /api/expedientes/{ack}           estado y, si ya se decidió, la respuesta
Portal (lo usa una persona de la entidad):
  GET  /portal                          expedientes por entidad, decisión y modo de evaluación
  POST /portal/{ack}/decidir            aprobar · rechazar · pedir documento  (avisa a Autoland por webhook)
  POST /portal/entidades/{nombre}/modo  evaluación automática o manual (en el portal)

Modo de evaluación por entidad: «automatica» = el motor de reglas de la propia entidad responde al instante (como el
pre-scoring de un banco); «manual» = el expediente espera a que un evaluador decida en el portal.
"""
from __future__ import annotations

import csv
import html
import json
import logging
import os
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, Form, Header, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

log = logging.getLogger("servicio_entidades")
ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed" / "entidades_servicio.csv"
_lock = threading.RLock()
_db_cache: dict[str, sqlite3.Connection] = {}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS entidades (nombre TEXT PRIMARY KEY, ingreso_min REAL, ratio_cuota_max REAL, tasa_anual REAL,
    plazo_max INTEGER, monto_max REAL, evaluacion TEXT, convenios TEXT);
CREATE TABLE IF NOT EXISTS expedientes (ack TEXT PRIMARY KEY, entidad TEXT, tenant TEXT, expediente_id TEXT, recibido TEXT,
    datos TEXT, callback_url TEXT, estado TEXT, resultado TEXT, detalle TEXT, documento TEXT, cuota REAL,
    tasa_anual REAL, decidido_por TEXT, decidido TEXT, notificado INTEGER DEFAULT 0);
"""


def _token() -> str:
    return os.environ.get("ENTIDADES_TOKEN", "desarrollo-local")


def _ruta_db() -> Path:
    base = Path(os.environ.get("ENTIDADES_DB_DIR") or os.environ.get("RUNTIME_DIR") or ROOT / "data" / "runtime")
    base.mkdir(parents=True, exist_ok=True)
    return base / "servicio_entidades.sqlite"


def db() -> sqlite3.Connection:
    ruta = str(_ruta_db())
    with _lock:
        if ruta not in _db_cache:
            con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
            con.row_factory = sqlite3.Row
            con.executescript(ESQUEMA)
            _migrar(con)
            if not con.execute("SELECT COUNT(*) FROM entidades").fetchone()[0]:
                _sembrar(con)
            _db_cache[ruta] = con
        return _db_cache[ruta]


def _migrar(con: sqlite3.Connection) -> None:
    """Bases creadas antes de las concesionarias: agrega `convenios` y `tenant` y completa los convenios de la semilla."""
    columnas = {t: {c[1] for c in con.execute(f"PRAGMA table_info({t})")} for t in ("entidades", "expedientes")}
    if "convenios" not in columnas["entidades"]:
        con.execute("ALTER TABLE entidades ADD COLUMN convenios TEXT")
        with open(SEED, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                con.execute("UPDATE entidades SET convenios=? WHERE nombre=?", (r.get("convenios", ""), r["entidad"]))
    if "tenant" not in columnas["expedientes"]:
        con.execute("ALTER TABLE expedientes ADD COLUMN tenant TEXT DEFAULT 'autoland-norte'")


def _sembrar(con: sqlite3.Connection) -> None:
    with open(SEED, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            con.execute("INSERT INTO entidades VALUES (?,?,?,?,?,?,?,?)",
                        (r["entidad"], float(r["ingreso_min"]), float(r["ratio_cuota_max"]), float(r["tasa_anual"]),
                         int(r["plazo_max"]), float(r["monto_max"]), r["evaluacion"], r.get("convenios", "")))


def reiniciar() -> None:
    """Borra expedientes y vuelve a la semilla (lo usa el /reiniciar de la demo y las pruebas)."""
    con = db()
    with _lock:
        con.executescript("DELETE FROM expedientes; DELETE FROM entidades;")
        _sembrar(con)


def _cuota(monto: float, tasa_anual: float, meses: int) -> float:
    i = tasa_anual / 100 / 12
    return monto / meses if i == 0 else monto * i / (1 - (1 + i) ** -meses)


def evaluar_automatico(ent: sqlite3.Row, datos: dict) -> dict:
    """Motor de reglas de la entidad (su pre-scoring). También se muestra como sugerencia al evaluador humano."""
    docs = datos.get("documentos") or {}
    if "boleta" not in docs:
        return {"resultado": "falta_documento", "documento": "boleta de pago o comprobante de ingresos",
                "detalle": "Se requiere sustento de ingresos"}
    ingreso = float(docs["boleta"].get("ingreso_neto") or datos.get("ingreso_mensual") or 0)
    monto, meses = float(datos.get("monto_financiar") or 0), int(datos.get("plazo_meses") or 0)
    if meses <= 0 or meses > ent["plazo_max"] or monto > ent["monto_max"]:
        return {"resultado": "rechazada", "detalle": "Monto o plazo fuera de la política de la entidad"}
    cuota = _cuota(monto, ent["tasa_anual"], meses)
    if ingreso < ent["ingreso_min"] or ingreso <= 0 or cuota / ingreso > ent["ratio_cuota_max"]:
        return {"resultado": "rechazada", "detalle": f"Capacidad de pago insuficiente (cuota S/ {cuota:,.0f})"}
    return {"resultado": "aprobada", "tasa_anual": ent["tasa_anual"], "cuota": round(cuota, 2),
            "detalle": f"Aprobado a {ent['tasa_anual']}% anual"}


# ---------------- API ----------------
app = FastAPI(title="Servicio de entidades financieras", version="1.0")


class ExpedienteIn(BaseModel):
    entidad: str
    tenant: str = Field("autoland-norte", description="Concesionaria que envía el expediente (TEN-07)")
    expediente_id: str = Field(min_length=3, max_length=40)
    callback_url: str | None = None
    datos: dict


def _auth(x_token: str | None) -> None:
    if x_token != _token():
        raise HTTPException(401, "token inválido")


def _respuesta(r: sqlite3.Row) -> dict:
    out = {"ack": r["ack"], "entidad": r["entidad"], "tenant": r["tenant"], "expediente_id": r["expediente_id"],
           "estado": r["estado"]}
    if r["estado"] == "decidido":
        out.update({k: r[k] for k in ("resultado", "detalle", "documento", "cuota", "tasa_anual") if r[k] is not None})
    return out


@app.post("/api/expedientes")
def recibir(body: ExpedienteIn, x_token: str | None = Header(None)) -> dict:
    _auth(x_token)
    con = db()
    ent = con.execute("SELECT * FROM entidades WHERE nombre=?", (body.entidad,)).fetchone()
    if ent is None:
        raise HTTPException(404, f"Entidad desconocida: {body.entidad}")
    if body.tenant not in (ent["convenios"] or "").split(";"):  # solo concesionarias con convenio
        raise HTTPException(403, f"{body.entidad} no tiene convenio con {body.tenant}")
    ack = "ACK-" + uuid.uuid4().hex[:8].upper()
    ahora = datetime.now().isoformat(timespec="seconds")
    with _lock:
        con.execute("INSERT INTO expedientes (ack, entidad, tenant, expediente_id, recibido, datos, callback_url, estado) "
                    "VALUES (?,?,?,?,?,?,?,?)", (ack, body.entidad, body.tenant, body.expediente_id, ahora,
                                                json.dumps(body.datos, ensure_ascii=False), body.callback_url, "pendiente"))
    if ent["evaluacion"] == "automatica":
        _decidir(ack, evaluar_automatico(ent, body.datos), "motor automático", notificar=False)
    return _respuesta(con.execute("SELECT * FROM expedientes WHERE ack=?", (ack,)).fetchone())


@app.get("/api/expedientes/{ack}")
def estado(ack: str, x_token: str | None = Header(None)) -> dict:
    _auth(x_token)
    r = db().execute("SELECT * FROM expedientes WHERE ack=?", (ack,)).fetchone()
    if r is None:
        raise HTTPException(404, "expediente no encontrado")
    return _respuesta(r)


def _decidir(ack: str, r: dict, quien: str, notificar: bool = True) -> None:
    con = db()
    with _lock:
        con.execute("UPDATE expedientes SET estado='decidido', resultado=?, detalle=?, documento=?, cuota=?, tasa_anual=?, "
                    "decidido_por=?, decidido=? WHERE ack=?",
                    (r["resultado"], r.get("detalle"), r.get("documento"), r.get("cuota"), r.get("tasa_anual"), quien,
                     datetime.now().isoformat(timespec="seconds"), ack))
    if notificar:  # en segundo plano: el evaluador no espera a que Autoland redacte el aviso al cliente
        threading.Thread(target=notificar_autoland, args=(ack,), daemon=True).start()


def notificar_autoland(ack: str) -> bool:
    """Webhook a Autoland con la respuesta (3 intentos). Si no llega, Autoland la consulta igual por la API."""
    con = db()
    r = con.execute("SELECT * FROM expedientes WHERE ack=?", (ack,)).fetchone()
    if not r or not r["callback_url"]:
        return False
    for _ in range(3):
        try:
            httpx.post(r["callback_url"], json=_respuesta(r), headers={"X-Token": _token()}, timeout=10).raise_for_status()
            with _lock:
                con.execute("UPDATE expedientes SET notificado=1 WHERE ack=?", (ack,))
            return True
        except Exception as e:  # Autoland caído: se reintenta; el portal muestra «sin notificar»
            log.warning("Webhook a Autoland falló (%s)", type(e).__name__)
    return False


# ---------------- portal del evaluador ----------------
_CSS = """body{font-family:system-ui,sans-serif;margin:24px;color:#1d2433;background:#f6f7fb}h1{font-size:22px}
h2{font-size:17px;margin-top:28px}table{border-collapse:collapse;width:100%;background:#fff}
td,th{border:1px solid #dde1ea;padding:6px 8px;font-size:13px;text-align:left;vertical-align:top}
th{background:#eef1f7}.ok{color:#137333}.no{color:#b3261e}.pend{color:#a15c00}form{display:inline}
button{margin:2px;padding:4px 8px;cursor:pointer}input[type=text]{width:180px}small{color:#5b6475}"""


def _mascara_dni(d: str | None) -> str:
    return f"****{str(d)[-4:]}" if d else "—"


@app.get("/portal", response_class=HTMLResponse)
def portal() -> str:
    con = db()
    partes = [f"<html><head><meta charset='utf-8'><title>Portal del evaluador</title><style>{_CSS}</style></head><body>",
              "<h1>Portal del evaluador · entidades financieras</h1>",
              "<p><small>Servicio independiente de Autoland. Cada decisión se avisa a Autoland por webhook.</small></p>"]
    for ent in con.execute("SELECT * FROM entidades ORDER BY nombre"):
        otro = "manual" if ent["evaluacion"] == "automatica" else "automatica"
        partes.append(f"<h2>{html.escape(ent['nombre'])} · evaluación <b>{ent['evaluacion']}</b> "
                      f"<form method='post' action='/portal/entidades/{html.escape(ent['nombre'])}/modo'>"
                      f"<input type='hidden' name='modo' value='{otro}'><button>Cambiar a {otro}</button></form></h2>"
                      f"<small>Política: ingreso mínimo S/ {ent['ingreso_min']:,.0f} · cuota/ingreso ≤ "
                      f"{ent['ratio_cuota_max']:.0%} · tasa {ent['tasa_anual']}% · plazo ≤ {ent['plazo_max']} meses · "
                      f"monto ≤ S/ {ent['monto_max']:,.0f}</small>")
        filas = con.execute("SELECT * FROM expedientes WHERE entidad=? ORDER BY recibido DESC LIMIT 30", (ent["nombre"],)).fetchall()
        if not filas:
            partes.append("<p><small>Sin expedientes.</small></p>")
            continue
        partes.append(f"<small>Convenio con: {html.escape((ent['convenios'] or '').replace(';', ', '))}</small>")
        partes.append("<table><tr><th>Recibido</th><th>Concesionaria · expediente</th><th>Solicitud</th><th>Documentos</th>"
                      "<th>Sugerencia del motor</th><th>Estado / decisión</th></tr>")
        for r in filas:
            d = json.loads(r["datos"])
            docs = d.get("documentos") or {}
            sug = evaluar_automatico(ent, d)
            solicitud = (f"{html.escape(str(d.get('modelo', '—')))} · S/ {float(d.get('monto_financiar') or 0):,.0f} a "
                         f"{d.get('plazo_meses')} meses<br>ingreso declarado S/ {float(d.get('ingreso_mensual') or 0):,.0f}"
                         f" · DNI {_mascara_dni(d.get('dni'))}")
            documentos = "<br>".join(f"{html.escape(t)}" + (f": neto S/ {float(v.get('ingreso_neto') or 0):,.0f}"
                                                              if t == "boleta" else "") for t, v in docs.items()) or "—"
            if r["estado"] == "decidido":
                clase = {"aprobada": "ok", "rechazada": "no"}.get(r["resultado"], "pend")
                estado = (f"<span class='{clase}'>{html.escape(r['resultado'])}</span><br><small>{html.escape(r['detalle'] or '')}"
                          f"<br>por {html.escape(r['decidido_por'] or '')} · "
                          f"{'avisado a Autoland' if r['notificado'] or not r['callback_url'] else 'sin avisar'}</small>")
            else:
                a = html.escape(r["ack"])
                estado = (f"<span class='pend'>pendiente</span><br>"
                          f"<form method='post' action='/portal/{a}/decidir'><input type='hidden' name='resultado' value='aprobada'>"
                          f"<button>Aprobar</button></form>"
                          f"<form method='post' action='/portal/{a}/decidir'><input type='hidden' name='resultado' value='rechazada'>"
                          f"<input type='text' name='detalle' placeholder='motivo del rechazo'><button>Rechazar</button></form>"
                          f"<form method='post' action='/portal/{a}/decidir'><input type='hidden' name='resultado' value='falta_documento'>"
                          f"<input type='text' name='documento' placeholder='documento que falta'><button>Pedir documento</button></form>")
            partes.append(f"<tr><td>{r['recibido'][5:16].replace('T', ' ')}</td><td>{html.escape(r['tenant'] or '')}<br>"
                          f"{html.escape(r['expediente_id'])}<br>"
                          f"<small>{html.escape(r['ack'])}</small></td><td>{solicitud}</td><td>{documentos}</td>"
                          f"<td>{html.escape(sug['resultado'])}<br><small>{html.escape(sug.get('detalle', ''))}</small></td>"
                          f"<td>{estado}</td></tr>")
        partes.append("</table>")
    partes.append("</body></html>")
    return "".join(partes)


@app.post("/portal/{ack}/decidir")
def decidir(ack: str, resultado: str = Form(...), detalle: str = Form(""), documento: str = Form("")):
    con = db()
    r = con.execute("SELECT * FROM expedientes WHERE ack=?", (ack,)).fetchone()
    if r is None or r["estado"] == "decidido":
        raise HTTPException(409, "expediente inexistente o ya decidido")
    if resultado not in {"aprobada", "rechazada", "falta_documento"}:
        raise HTTPException(422, "resultado inválido")
    ent = con.execute("SELECT * FROM entidades WHERE nombre=?", (r["entidad"],)).fetchone()
    datos = json.loads(r["datos"])
    respuesta = {"resultado": resultado}
    if resultado == "aprobada":
        cuota = _cuota(float(datos.get("monto_financiar") or 0), ent["tasa_anual"], int(datos.get("plazo_meses") or 1))
        respuesta.update(tasa_anual=ent["tasa_anual"], cuota=round(cuota, 2),
                         detalle=detalle or f"Aprobado a {ent['tasa_anual']}% anual")
    elif resultado == "rechazada":
        respuesta["detalle"] = detalle or "No cumple la política de la entidad"
    else:
        respuesta.update(documento=documento or "documento adicional", detalle="La entidad requiere un documento adicional")
    _decidir(ack, respuesta, "evaluador (portal)")
    return RedirectResponse("/portal", status_code=303)


@app.post("/portal/entidades/{nombre}/modo")
def cambiar_modo(nombre: str, modo: str = Form(...)):
    if modo not in {"automatica", "manual"}:
        raise HTTPException(422, "modo inválido")
    with _lock:
        db().execute("UPDATE entidades SET evaluacion=? WHERE nombre=?", (modo, nombre))
    return RedirectResponse("/portal", status_code=303)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "entidades": [r["nombre"] for r in db().execute("SELECT nombre FROM entidades")]}
