"""Backoffice del personal (DEM-01, TEN-06): sesión por concesionaria y rol, bandeja HITL, CRM, tablero y analista.

Reemplaza los comandos de prueba (`/rol`, `/corregir`, `/reporte`): el rol de cada decisión sale de la sesión
autenticada y cada acción queda trazada con el usuario que la hizo. Todo se ejecuta dentro de la concesionaria de la
sesión: un usuario de Motor Andino no puede ver ni decidir trámites de otra concesionaria (TEN-04).
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Cookie, Form, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from autoland import bandeja, identidad, tenant
from autoland import governance as gov
from autoland.decision.politica import puede
from autoland.knowledge.pii import enmascarar

COOKIE = "autoland_sesion"
STATIC = Path(__file__).parent / "static"
router = APIRouter()

# Qué escribir en cada tipo de espera (los nodos del BPMN interpretan el texto y validan el rol)
AYUDA = {"hitl_descuento": "Escribe «apruebo» o «rechazo».",
         "hitl_disponibilidad": "Escribe el VIN disponible (ej. «disponible AL00012») o «sin stock».",
         "hitl_alternativa": "Escribe el VIN de la alternativa o «ninguna».",
         "hitl_datos": "Escribe los datos corregidos (ej. «dni 45781236 ingreso neto 5680»).",
         "hitl_decision": "Escribe «apruebo», «rechazo» o el nombre de otra entidad."}


def _sesion(token: str | None) -> dict:
    s = identidad.verificar(token)
    if s is None:
        raise HTTPException(401, "Inicia sesión en /backoffice/login")
    return s


LOGIN = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,
initial-scale=1"><title>Backoffice · Autoland</title><style>body{font:15px/1.5 system-ui,sans-serif;background:#f6f5f2;
display:grid;place-items:center;height:100vh;margin:0}form{background:#fff;border:1px solid #e5e2dc;border-radius:14px;
padding:26px 28px;width:320px}h1{font-size:20px;margin:0 0 4px}p{color:#77746d;margin:0 0 16px;font-size:13px}
label{display:block;font-size:13px;margin:10px 0 4px}input{width:100%;box-sizing:border-box;padding:9px 10px;
border:1px solid #d6d2ca;border-radius:8px;font:inherit}button{margin-top:16px;width:100%;padding:10px;border:0;
border-radius:8px;background:#d9622b;color:#fff;font:inherit;cursor:pointer}.e{color:#b3261e;font-size:13px}</style>
</head><body><form method="post" action="/backoffice/login"><h1>Backoffice</h1><p>Personal de la concesionaria</p>
{{ERROR}}<label>Usuario</label><input name="usuario" autocomplete="username" required autofocus>
<label>Contraseña</label><input name="clave" type="password" autocomplete="current-password" required>
<button>Entrar</button></form></body></html>"""


@router.get("/backoffice/login", response_class=HTMLResponse)
def login_form(error: int = 0) -> str:
    return LOGIN.replace("{{ERROR}}", '<p class="e">Usuario o contraseña incorrectos.</p>' if error else "")


@router.post("/backoffice/login")
def login(usuario: str = Form(...), clave: str = Form(...)):
    u = identidad.autenticar(usuario, clave)
    if u is None:
        return RedirectResponse("/backoffice/login?error=1", status_code=303)
    with tenant.usar(u["tenant"]):
        gov.trazar(f"bo:{u['usuario']}", "backoffice", "login", u["usuario"], "inicio_sesion", {"rol": u["rol"]})
    r = RedirectResponse("/backoffice", status_code=303)
    r.set_cookie(COOKIE, identidad.firmar(u), httponly=True, samesite="strict", max_age=identidad.DURACION_S)
    return r


@router.get("/backoffice/salir")
def salir():
    r = RedirectResponse("/backoffice/login", status_code=303)
    r.delete_cookie(COOKIE)
    return r


@router.get("/backoffice")
def app_backoffice(autoland_sesion: str | None = Cookie(None)):
    if identidad.verificar(autoland_sesion) is None:
        return RedirectResponse("/backoffice/login", status_code=303)
    return FileResponse(STATIC / "backoffice.html", headers={"Cache-Control": "no-cache, must-revalidate"})


@router.get("/api/bo/yo")
def yo(autoland_sesion: str | None = Cookie(None)) -> dict:
    s = _sesion(autoland_sesion)
    return {**{k: s[k] for k in ("usuario", "nombre", "rol", "tenant")}, "concesionaria": tenant.nombre(s["tenant"]),
            "permisos": {p: puede(s["rol"], p) for p in ("ver_reporte", "investigar", "revisar_rechazos")}}


# ---------------- bandeja HITL ----------------
@router.get("/api/bo/bandeja")
def ver_bandeja(autoland_sesion: str | None = Cookie(None)) -> list[dict]:
    s = _sesion(autoland_sesion)
    with tenant.usar(s["tenant"]):
        return [{**f, "ayuda": AYUDA.get(f["tipo"], ""), "puedo": s["rol"] in f["roles"]} for f in bandeja.pendientes()]


class Decision(BaseModel):
    texto: str = Field(min_length=1, max_length=500)


@router.post("/api/bo/bandeja/{thread_id:path}")
async def decidir(thread_id: str, body: Decision, autoland_sesion: str | None = Cookie(None)) -> dict:
    """Una persona del personal atiende una espera: reanuda el trámite con el rol de su sesión (el nodo lo valida)."""
    from autoland.chat import reanudar

    s = _sesion(autoland_sesion)
    if tenant.de_hilo(thread_id) != s["tenant"]:
        raise HTTPException(404, "Trámite no encontrado")               # nunca se confirma que exista en otra concesionaria
    with tenant.usar(s["tenant"]):
        espera = bandeja.es_pendiente(thread_id)
        if espera is None:
            raise HTTPException(409, "Ese trámite ya no está esperando una decisión")
        if s["rol"] not in espera["roles"]:
            raise HTTPException(403, f"Tu rol ({s['rol']}) no puede atender esta espera")
        gov.trazar(thread_id, "backoffice", "decision", s["usuario"], "decision_humana",
                   {"tipo": espera["tipo"], "rol": s["rol"], "texto": enmascarar(body.texto)[:200]})
    tenant.fijar(s["tenant"])
    msgs = await run_in_threadpool(reanudar, thread_id, f"backoffice {s['usuario']}", 0, body.texto, s["rol"])
    with tenant.usar(s["tenant"]):
        sigue = bandeja.es_pendiente(thread_id)
    return {"mensajes": msgs, "sigue_esperando": bool(sigue)}


# ---------------- CRM (lectura) ----------------
def _filas(sql: str, s: dict) -> list[dict]:
    from autoland.tools import crm

    with tenant.usar(s["tenant"]):
        return crm._rows(sql)


@router.get("/api/bo/reservas")
def reservas(autoland_sesion: str | None = Cookie(None)) -> list[dict]:
    return _filas("SELECT id, modelo, sede, descuento_pct, estado, vin, precio_final, creado, actualizado FROM consultas "
                  "ORDER BY actualizado DESC LIMIT 100", _sesion(autoland_sesion))


@router.get("/api/bo/expedientes")
def expedientes(autoland_sesion: str | None = Cookie(None)) -> list[dict]:
    filas = _filas("SELECT id, dni, modelo, vin, monto_financiar, plazo_meses, entidad, estado, creado, actualizado "
                   "FROM expedientes ORDER BY actualizado DESC LIMIT 100", _sesion(autoland_sesion))
    for f in filas:
        f["dni"] = f"****{str(f['dni'])[-4:]}" if f.get("dni") else ""
    return filas


@router.get("/api/bo/inventario")
def inventario(autoland_sesion: str | None = Cookie(None)) -> list[dict]:
    return _filas("SELECT vin, marca, modelo, condicion, anio, color, sede, estado FROM inventario ORDER BY sede, modelo",
                  _sesion(autoland_sesion))


@router.get("/api/bo/alertas")
def alertas(autoland_sesion: str | None = Cookie(None)) -> list[dict]:
    return _filas("SELECT destino, texto, creado FROM alertas ORDER BY id DESC LIMIT 50", _sesion(autoland_sesion))


@router.get("/api/bo/tablero")
def ver_tablero(autoland_sesion: str | None = Cookie(None)) -> dict:
    from autoland.reporting import revision_moderacion, salud_conversacional, tablero

    s = _sesion(autoland_sesion)
    if not puede(s["rol"], "ver_reporte") and s["rol"] != "admin":
        raise HTTPException(403, "Tu rol no puede ver el tablero")
    with tenant.usar(s["tenant"]):
        return {"tablero": tablero(), "salud": salud_conversacional(), "moderacion": revision_moderacion()}


class Pregunta(BaseModel):
    pregunta: str = Field(min_length=3, max_length=600)


@router.post("/api/bo/analista")
async def analista(body: Pregunta, autoland_sesion: str | None = Cookie(None)) -> dict:
    """Analista virtual (Deep Agent) sobre los datos de la concesionaria de la sesión (DA-10)."""
    from autoland import chat

    s = _sesion(autoland_sesion)
    if not puede(s["rol"], "investigar"):
        raise HTTPException(403, "Tu rol no puede usar el analista virtual")
    tid = tenant.hilo(s["tenant"], "bo-" + re.sub(r"[^\w]", "-", s["usuario"])) if s["tenant"] != tenant.PREDETERMINADO \
        else "bo-" + re.sub(r"[^\w]", "-", s["usuario"])
    chat._sesion(tid)["rol"] = s["rol"]
    tenant.fijar(s["tenant"])
    r = await run_in_threadpool(chat.responder, tid, f"/investigar {body.pregunta}")
    return {"mensajes": r["mensajes"]}
