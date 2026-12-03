"""API REST + interfaz de chat (una sola caja de texto).

Ejecutar:  uvicorn autoland.api.main:app --reload --port 8000   ->  http://localhost:8000
En AWS esta misma app corre en un contenedor (ECS Fargate / App Runner) detrás de un ALB.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import html
import json

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.concurrency import iterate_in_threadpool, run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from autoland.chat import responder, responder_stream
from autoland.config import settings
from autoland import produccion, tenant

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"
PORTADA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,
initial-scale=1"><title>Autoland · plataforma para concesionarias</title><style>
body{font:15px/1.5 system-ui,sans-serif;background:#f6f5f2;color:#1d1d1b;margin:0;padding:48px 20px}
main{max-width:760px;margin:0 auto}h1{font-size:26px;margin:0 0 4px}p{color:#77746d;margin:0 0 28px}
.t{display:block;background:#fff;border:1px solid #e5e2dc;border-radius:14px;padding:16px 18px;margin:12px 0;
color:inherit;text-decoration:none}.t:hover{border-color:#d9622b}.t b{display:block;font-size:17px}
.t span{display:block;color:#5b5953}.t small{color:#9b988f}footer{margin-top:28px;font-size:13px;color:#9b988f}
</style></head><body><main><h1>Autoland</h1><p>Plataforma de atención agéntica para concesionarias. Elige tu
concesionaria:</p>{{TARJETAS}}<footer>¿Trabajas en una concesionaria? Entra al <a href="/backoffice">backoffice</a>.
</footer></main></body></html>"""



class ChatIn(BaseModel):
    thread_id: str = Field(min_length=4, max_length=64)
    mensaje: str = Field(max_length=4000)
    tenant: str = Field(tenant.PREDETERMINADO, max_length=40, description="Concesionaria del portal (TEN-05)")


def _hilo(t: str, conversacion: str) -> str:
    """Conversación interna `{tenant}:{conversación}`. La concesionaria sale del portal, nunca del mensaje."""
    if not tenant.valido(t):
        raise HTTPException(404, f"Concesionaria desconocida: {t}")
    if ":" in conversacion:  # el cliente no puede «elegir» otra concesionaria por el identificador
        raise HTTPException(422, "Identificador de conversación inválido")
    return tenant.hilo(t, conversacion) if t != tenant.PREDETERMINADO else conversacion


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Carga el modelo, el grafo y el índice RAG al iniciar (la primera respuesta no espera la carga).

    Verifica cada componente: en producción (AUTOLAND_ENTORNO=produccion) no arranca si alguno usa un respaldo."""
    from autoland.graphs.supervisor import grafo

    logging.getLogger("autoland").info("Entorno: %s · LLM: %s · decisión: %s · RAG: %s", produccion.entorno(),
                                       settings.llm_backend, settings.decision_backend, settings.rag_backend)
    app.state.salud = await run_in_threadpool(produccion.verificar)
    produccion.exigir(app.state.salud)
    grafo()
    from autoland.llm import precargar

    if await run_in_threadpool(precargar):  # Ollama: el modelo queda en memoria (OLLAMA_KEEP_ALIVE)
        logging.getLogger("autoland").info("Modelo de Ollama cargado en memoria")
    from autoland import moderacion

    if await run_in_threadpool(moderacion.precargar):  # Llama Guard también queda en memoria
        logging.getLogger("autoland").info("Moderador Llama Guard cargado en memoria")
    from autoland import planificador
    from autoland.config import env

    if env("PLANIFICADOR", "1") == "1":  # plazos reales (INT-05); las pruebas lo apagan y mueven el reloj a mano
        planificador.iniciar()
    yield
    planificador.detener()


app = FastAPI(title="Autoland · Automatización agéntica", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

from autoland.api import backoffice  # noqa: E402

app.include_router(backoffice.router)


@app.get("/")
def portada() -> HTMLResponse:
    """Portada de la plataforma: el portal de cada concesionaria."""
    tarjetas = "".join(
        f'<a class="t" href="/c/{t}"><b>{html.escape(d.get("nombre", t))}</b><span>{html.escape(d.get("perfil", ""))}</span>'
        f'<small>{html.escape(", ".join(d.get("sedes") or []))}</small></a>' for t, d in tenant.registro().items())
    return HTMLResponse(PORTADA.replace("{{TARJETAS}}", tarjetas), headers={"Cache-Control": "no-cache"})


@app.get("/c/{t}")
def portal(t: str) -> FileResponse:
    """Portal del cliente de una concesionaria (sin inicio de sesión: entra por la dirección de su concesionaria)."""
    if not tenant.valido(t):
        raise HTTPException(404, "Concesionaria desconocida")
    # sin caché: tras actualizar el sistema, el navegador siempre carga la interfaz nueva
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache, must-revalidate"})


@app.get("/api/tenants/{t}")
def info_tenant(t: str) -> dict:
    if not tenant.valido(t):
        raise HTTPException(404, "Concesionaria desconocida")
    d = tenant.info(t)
    return {"id": t, "nombre": d.get("nombre", t), "perfil": d.get("perfil", ""), "sedes": d.get("sedes", [])}


@app.post("/api/chat")
async def chat(body: ChatIn) -> dict:
    tid = _hilo(body.tenant, body.thread_id)
    tenant.fijar(body.tenant)  # el contexto de esta petición (lo heredan los hilos de trabajo)
    return await run_in_threadpool(responder, tid, body.mensaje)


@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn) -> StreamingResponse:
    """Server-Sent Events: un evento por mensaje apenas el nodo del grafo que lo produce termina (grafo.stream)."""
    tid = _hilo(body.tenant, body.thread_id)
    tenant.fijar(body.tenant)

    async def eventos():
        async for ev in iterate_in_threadpool(responder_stream(tid, body.mensaje)):
            yield f"event: {ev['evento']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(eventos(), media_type="text/event-stream")


@app.post("/api/documentos/{thread_id}")
async def subir_documento(thread_id: str, archivo: UploadFile = File(...), t: str = tenant.PREDETERMINADO) -> dict:
    """INT-04: el cliente sube su DNI o boleta (PDF o imagen). Devuelve el nombre con que se adjunta en el chat."""
    from autoland.tools import documentos

    tid = _hilo(t, thread_id)
    contenido = await archivo.read(documentos.MAX_BYTES + 1)
    try:
        nombre = documentos.guardar(tid, archivo.filename or "documento", contenido)
    except documentos.DocumentoInvalido as e:
        raise HTTPException(422, str(e)) from e
    return {"nombre": nombre}


@app.get("/api/buzon/{thread_id}")
def buzon_de(thread_id: str, desde: int = 0, t: str = tenant.PREDETERMINADO) -> dict:
    """Mensajes que llegaron sin que el cliente escribiera (respuesta de la entidad, recordatorios, vencimientos)."""
    from autoland import buzon
    from autoland.chat import _info

    tid = _hilo(t, thread_id)
    with tenant.usar(t):
        msgs = buzon.desde(tid, desde)
        return {"mensajes": msgs, "ultimo": msgs[-1]["id"] if msgs else desde, **(_info(tid) if msgs else {})}


@app.get("/api/tramites/{thread_id}")
def mis_tramites(thread_id: str, t: str = tenant.PREDETERMINADO) -> dict:
    """Portal del cliente (DEM-02): estado de los trámites de SU conversación y el historial de avisos."""
    from autoland import postventa
    from autoland.tools import crm, mensajeria

    tid = _hilo(t, thread_id)
    with tenant.usar(t):
        consultas = crm._rows("SELECT * FROM consultas WHERE thread_id=? ORDER BY actualizado DESC", (tid,))
        exps = crm._rows("SELECT * FROM expedientes WHERE thread_id=? ORDER BY actualizado DESC", (tid,))
        return {"tramites": [postventa._describir("consultas", f) for f in consultas]
                + [postventa._describir("expedientes", f) for f in exps],
                "notificaciones": [{k: n[k] for k in ("ts", "canal", "asunto", "estado")} for n in mensajeria.notificaciones(tid)]}


@app.post("/api/entidades/respuesta")
async def respuesta_entidad(body: dict, x_token: str | None = Header(None)) -> dict:
    """Webhook del servicio de entidades (INT-03): un evaluador decidió; se reanuda el trámite de esa conversación.
    El expediente se busca solo en la base de la concesionaria indicada (TEN-07)."""
    from autoland.chat import reanudar
    from autoland.tools import crm, entidades

    if x_token != entidades.token():
        raise HTTPException(401, "token inválido")
    t = str(body.get("tenant") or tenant.PREDETERMINADO)
    if not tenant.valido(t):
        raise HTTPException(404, "concesionaria desconocida")
    with tenant.usar(t):
        exp = crm.expediente_por_id(str(body.get("expediente_id", "")))
    if exp is None:
        raise HTTPException(404, "expediente desconocido")
    msgs = await run_in_threadpool(reanudar, exp["thread_id"], f"respuesta de {body.get('entidad', 'la entidad')}")
    return {"ok": True, "mensajes": len(msgs)}


@app.get("/salud")
def salud(horas: float | None = None) -> dict:
    """Salud conversacional (errores, bucles, derivaciones, textos descartados…) y alertas según policy.yaml."""
    from autoland.reporting import salud_conversacional

    return salud_conversacional(horas)


@app.get("/health")
def health():
    """Estado de cada componente. En producción responde 503 si alguno no está listo."""
    salud = produccion.verificar(cargar=False)
    ok = salud["listo"] or not produccion.es_produccion()
    return JSONResponse({"ok": ok, "llm": settings.llm_backend, **salud}, status_code=200 if ok else 503)
