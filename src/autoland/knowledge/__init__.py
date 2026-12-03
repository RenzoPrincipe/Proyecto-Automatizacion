"""CAPA DE CONOCIMIENTO + A0 Ingesta.

- RAG_BACKEND=chroma  -> Chroma persistente + embeddings multilingües de Hugging Face (local)
- RAG_BACKEND=keyword -> recuperador por palabras clave sin dependencias (pruebas)
- A futuro en AWS: pgvector (langchain-postgres) cambiando solo get_vectorstore().
Colecciones: catálogo, precios, políticas, criterios de entidades.
"""
from __future__ import annotations

import csv
import logging
from functools import lru_cache
from pathlib import Path

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_text_splitters import RecursiveCharacterTextSplitter

from autoland.config import ROOT, env, settings
from autoland.knowledge.pii import enmascarar
from autoland.textutil import norm

log = logging.getLogger(__name__)
KNOW = ROOT / "data" / "knowledge"
SEED = ROOT / "data" / "seed"


CHUNK_SIZE, CHUNK_OVERLAP = 400, 40


def fragmentar(docs: list[Document]) -> list[Document]:
    """Documentos -> chunks (RecursiveCharacterTextSplitter): primero por línea y luego por oración."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP,
                                              separators=["\n## ", "\n", ". ", " ", ""])
    return splitter.split_documents(docs)


def cargar_documentos() -> list[Document]:
    """A0: ingesta multiformato (md + csv) -> chunks. Pasa la compuerta de datos personales antes de indexar."""
    return fragmentar(_documentos_fuente())


def _fuentes_tenant() -> tuple[list, Path]:
    """(archivos .md, carpeta de la semilla) de la concesionaria actual (TEN-03: una colección por tenant)."""
    from autoland import tenant

    t = tenant.actual()
    if t == tenant.PREDETERMINADO:
        return sorted(KNOW.glob("*.md")), SEED
    return sorted((KNOW / "tenants" / t).glob("*.md")), SEED / "tenants" / t


def _documentos_fuente() -> list[Document]:
    docs: list[Document] = []
    archivos, semilla = _fuentes_tenant()
    for md in archivos:
        coleccion = md.stem
        bloque = []
        for line in md.read_text(encoding="utf-8").splitlines():
            if line.startswith("#") and bloque:
                docs.append(Document(enmascarar("\n".join(bloque)), metadata={"coleccion": coleccion, "fuente": md.name}))
                bloque = []
            if line.strip():
                bloque.append(line)
        if bloque:
            docs.append(Document(enmascarar("\n".join(bloque)), metadata={"coleccion": coleccion, "fuente": md.name}))
    with open(semilla / "precios.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            docs.append(Document(f"Precio de lista {r['modelo']} {r['condicion']}: USD {r['precio_usd']} (S/ {r['precio_pen']}).",
                                 metadata={"coleccion": "precios", "fuente": "precios.csv"}))
    with open(semilla / "entidades.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            docs.append(Document(
                f"{r['entidad']}: ingreso mínimo S/ {r['ingreso_min']}, cuota máxima {float(r['ratio_cuota_max']):.0%} del ingreso, "
                f"tasa {r['tasa_anual']}% anual, plazo hasta {r['plazo_max']} meses, monto máximo S/ {r['monto_max']}.",
                metadata={"coleccion": "criterios_entidades", "fuente": "entidades.csv"}))
    return docs


class KeywordRetriever(BaseRetriever):
    """Recuperador por palabras clave sin dependencias. Es un Runnable (BaseRetriever): se enchufa con `|`."""
    docs: list[Document]
    k: int = 4

    def _get_relevant_documents(self, query: str, *, run_manager: CallbackManagerForRetrieverRun) -> list[Document]:
        q = set(w for w in norm(query).split() if len(w) > 3)
        scored = [(sum(1 for w in q if w in norm(d.page_content)), d) for d in self.docs]
        return [d for s, d in sorted(scored, key=lambda x: -x[0]) if s > 0][: self.k]


def get_vectorstore(rebuild: bool = False):
    from langchain_chroma import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings

    emb = HuggingFaceEmbeddings(model_name=env("EMBEDDINGS_MODEL",
                                               "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"))
    from autoland import tenant

    persist = settings.runtime_dir / "chroma"
    coleccion = "autoland" if tenant.actual() == tenant.PREDETERMINADO else f"autoland_{tenant.actual()}"
    vs = Chroma(collection_name=coleccion, embedding_function=emb, persist_directory=str(persist))
    if rebuild or not vs.get(limit=1)["ids"]:
        if rebuild:
            vs.reset_collection()
        vs.add_documents(cargar_documentos())
    return vs


def get_retriever():
    """Recuperador de la concesionaria actual (cada una con su colección)."""
    from autoland import tenant

    return _retriever(tenant.actual())


@lru_cache(maxsize=8)
def _retriever(_tenant: str):
    if settings.rag_backend == "chroma":
        try:
            return get_vectorstore().as_retriever(search_kwargs={"k": 4})
        except Exception as e:
            log.warning("Chroma no disponible (%s); uso recuperador por palabras clave", e)
    return KeywordRetriever(docs=cargar_documentos())


def buscar(query: str) -> list[Document]:
    return get_retriever().invoke(query)
