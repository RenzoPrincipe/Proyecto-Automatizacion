"""API REST + interfaz de chat (una sola caja de texto).

Ejecutar:  uvicorn autoland.api.main:app --reload --port 8000   ->  http://localhost:8000
En AWS esta misma app corre en un contenedor (ECS Fargate / App Runner) detrás de un ALB.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import json

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.concurrency import iterate_in_threadpool, run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from autoland.chat import responder, responder_stream
from autoland.config import settings
from autoland import produccion

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"



class ChatIn(BaseModel):
    thread_id: str = Field(min_length=4, max_length=64)
    mensaje: str = Field(max_length=4000)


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


@app.get("/")
def index() -> FileResponse:
    # sin caché: tras actualizar el sistema, el navegador siempre carga la interfaz nueva (p. ej. el clip 📎)
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache, must-revalidate"})


@app.post("/api/chat")
async def chat(body: ChatIn) -> dict:
    return await run_in_threadpool(responder, body.thread_id, body.mensaje)


@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn) -> StreamingResponse:
    """Server-Sent Events: un evento por mensaje apenas el nodo del grafo que lo produce termina (grafo.stream)."""
    async def eventos():
        async for ev in iterate_in_threadpool(responder_stream(body.thread_id, body.mensaje)):
            yield f"event: {ev['evento']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(eventos(), media_type="text/event-stream")


@app.post("/api/documentos/{thread_id}")
async def subir_documento(thread_id: str, archivo: UploadFile = File(...)) -> dict:
    """INT-04: el cliente sube su DNI o boleta (PDF o imagen). Devuelve el nombre con que se adjunta en el chat."""
    from autoland.tools import documentos

    contenido = await archivo.read(documentos.MAX_BYTES + 1)
    try:
        nombre = documentos.guardar(thread_id, archivo.filename or "documento", contenido)
    except documentos.DocumentoInvalido as e:
        raise HTTPException(422, str(e)) from e
    return {"nombre": nombre}


@app.get("/api/buzon/{thread_id}")
def buzon_de(thread_id: str, desde: int = 0) -> dict:
    """Mensajes que llegaron sin que el cliente escribiera (respuesta de la entidad, recordatorios, vencimientos)."""
    from autoland import buzon
    from autoland.chat import _info

    msgs = buzon.desde(thread_id, desde)
    return {"mensajes": msgs, "ultimo": msgs[-1]["id"] if msgs else desde, **(_info(thread_id) if msgs else {})}


@app.post("/api/entidades/respuesta")
async def respuesta_entidad(body: dict, x_token: str | None = Header(None)) -> dict:
    """Webhook del servicio de entidades (INT-03): un evaluador decidió; se reanuda el trámite de esa conversación."""
    from autoland.chat import reanudar
    from autoland.tools import crm, entidades

    if x_token != entidades.token():
        raise HTTPException(401, "token inválido")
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
