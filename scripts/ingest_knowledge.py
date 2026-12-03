"""A0 · Ingesta y conocimiento: (re)construye el índice RAG (catálogo, precios, políticas, criterios de entidades).

Aplica la compuerta de datos personales antes de indexar. Ejecuta tras cambiar data/knowledge o data/seed.
Uso:  python scripts/ingest_knowledge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autoland.config import settings  # noqa: E402
from autoland.knowledge import cargar_documentos, get_vectorstore  # noqa: E402


def main() -> None:
    from autoland import tenant

    for t in tenant.ids():  # una colección por concesionaria (TEN-03)
        with tenant.usar(t):
            print(f"== {tenant.nombre()} ({t})")
            _indexar()


def _indexar() -> None:
    docs = cargar_documentos()
    print(f"{len(docs)} fragmentos: " + ", ".join(sorted({d.metadata['coleccion'] for d in docs})))
    if settings.rag_backend != "chroma":
        print("RAG_BACKEND no es chroma: el recuperador por palabras clave no necesita índice.")
        return
    vs = get_vectorstore(rebuild=True)
    print("Índice Chroma reconstruido. Prueba:", vs.similarity_search("¿cuál es el umbral de descuento?", k=1)[0].page_content[:120])


if __name__ == "__main__":
    main()
