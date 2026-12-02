"""Exporta el grafo real de LangGraph (dibujado por la propia librería) a un HTML para el navegador.

    python scripts/exportar_grafo.py              # -> docs/grafo_langgraph_auto.html
    python scripts/exportar_grafo.py --salida X.html

No necesita el modelo entrenado ni GPU: usa `get_graph().draw_mermaid()` de los grafos compilados. Las aristas
salen de las anotaciones `-> Command[Literal[...]]` de cada nodo y del `path_map` del nodo `esperar`.
"""
from __future__ import annotations

import argparse
import html
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
os.environ.setdefault("LLM_BACKEND", "mock")

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from autoland.graphs import credito, reserva, supervisor  # noqa: E402


def diagramas() -> list[tuple[str, str, str]]:
    sup = supervisor.construir(InMemorySaver())
    return [
        ("Supervisor híbrido (grafo padre)", "src/autoland/graphs/supervisor.py · supervisor.construir().get_graph()",
         sup.get_graph().draw_mermaid()),
        ("AG-01 · Atender la consulta de reserva (subgrafo)", "src/autoland/graphs/reserva.py · reserva.subgrafo().get_graph()",
         reserva.subgrafo().get_graph().draw_mermaid()),
        ("AG-02 · Gestionar el expediente de crédito (subgrafo)", "src/autoland/graphs/credito.py · credito.subgrafo().get_graph()",
         credito.subgrafo().get_graph().draw_mermaid()),
        ("Vista completa: supervisor con los subgrafos expandidos", "supervisor.construir().get_graph(xray=True)",
         sup.get_graph(xray=True).draw_mermaid()),
    ]


PLANTILLA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Grafo LangGraph generado</title>
<style>
 body{{font-family:Segoe UI,Arial,sans-serif;margin:0 auto;max-width:1300px;padding:16px;background:#fff;color:#222}}
 section{{border:1px solid #ddd;border-radius:8px;padding:12px;margin:16px 0;overflow-x:auto}}
 h2{{font-size:1.1rem;margin:0 0 4px}} code{{background:#f4f4f4;padding:1px 4px;border-radius:4px}}
 p.fuente{{color:#555;margin:0 0 8px;font-size:.9rem}} details{{margin-top:8px}} pre.codigo{{white-space:pre-wrap;font-size:.8rem}}
</style></head><body>
<h1>Grafo LangGraph de Autoland (dibujado por LangGraph)</h1>
<p>Generado con <code>python scripts/exportar_grafo.py</code> a partir de <code>get_graph().draw_mermaid()</code>.
Las líneas punteadas son rutas condicionales (<code>Command(goto=...)</code> y la arista <code>esperar → volver</code>);
<code>esperar</code> es el nodo del <code>interrupt</code> (HITL). La versión comentada, con la comparación frente a los
BPMN TO-BE, está en <code>docs/grafo_langgraph.html</code> y <code>docs/grafo_langgraph_y_hitl.md</code>.</p>
{secciones}
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script>
<script>mermaid.initialize({{startOnLoad:true, securityLevel:'loose', maxEdges:1000, flowchart:{{htmlLabels:true}}}});</script>
</body></html>
"""


def html_grafo() -> str:
    secciones = "\n".join(
        f'<section><h2>{html.escape(t)}</h2><p class="fuente"><code>{html.escape(f)}</code></p>'
        f'<pre class="mermaid">\n{html.escape(m)}</pre>'
        f'<details><summary>Código Mermaid</summary><pre class="codigo">{html.escape(m)}</pre></details></section>'
        for t, f, m in diagramas())
    return PLANTILLA.format(secciones=secciones)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salida", default=str(RAIZ / "docs" / "grafo_langgraph_auto.html"))
    a = ap.parse_args()
    Path(a.salida).write_text(html_grafo(), encoding="utf-8")
    print(f"Grafo exportado: {a.salida}")


if __name__ == "__main__":
    main()
