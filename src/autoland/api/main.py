"""API REST + interfaz de chat (una sola caja de texto).

Ejecutar:  uvicorn autoland.api.main:app --reload --port 8000   ->  http://localhost:8000
En AWS esta misma app corre en un contenedor (ECS Fargate / App Runner) detrás de un ALB.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import json

from fastapi import FastAPI
from fastapi.concurrency import iterate_in_threadpool, run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from autoland.chat import responder, responder_stream
from autoland.config import settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
STATIC = Path(__file__).parent / "static"



class ChatIn(BaseModel):
    thread_id: str = Field(min_length=4, max_length=64)
    mensaje: str = Field(max_length=4000)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Carga el modelo, el grafo y el índice RAG al iniciar (la primera respuesta no espera la carga)."""
    from autoland.graphs.supervisor import grafo
    from autoland.knowledge import get_retriever
    from autoland.llm import get_llm

    logging.getLogger("autoland").info("Backend LLM: %s · decisión: %s · RAG: %s",
                                       settings.llm_backend, settings.decision_backend, settings.rag_backend)
    await run_in_threadpool(get_llm)
    await run_in_threadpool(get_retriever)
    grafo()
    yield


app = FastAPI(title="Autoland · Automatización agéntica", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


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


@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm": settings.llm_backend}
