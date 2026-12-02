"""El grafo que dibuja LangGraph coincide con las rutas del código (anotaciones Command[Literal[...]] y path_map)."""
import sys
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from autoland.graphs import credito, reserva, supervisor


def aristas(g) -> set[tuple[str, str]]:
    return {(e.source, e.target) for e in g.get_graph().edges}


def test_subgrafos_dibujan_cada_punto_hitl():
    r = aristas(reserva.subgrafo())
    for nodo, retorno in [("r_consolidar", "r_hitl_disp"), ("r_alternativa", "r_hitl_alt"),
                          ("r_descuento", "r_hitl_desc"), ("r_propuesta", "r_respuesta"), ("r_validar", "r_extraer")]:
        assert (nodo, "esperar") in r and ("esperar", retorno) in r
    assert {("r_orquestar", "r_disp"), ("r_disp", "r_consolidar"), ("r_respuesta", "r_confirmar")} <= r
    c = aristas(credito.subgrafo())
    for nodo, retorno in [("c_consolidar", "c_hitl_datos"), ("c_decidir", "c_hitl_dec"),
                          ("c_respuesta", "c_espera_entidad"), ("c_respuesta", "c_doc_adicional"), ("c_validar", "c_extraer")]:
        assert (nodo, "esperar") in c and ("esperar", retorno) in c
    assert {("c_orquestar", "c_doc"), ("c_doc_adicional", "c_enviar"), ("c_enviar", "__end__")} <= c


def test_supervisor_dibuja_el_ruteo():
    s = aristas(supervisor.construir(InMemorySaver()))
    assert {("orquestador", "ag01"), ("orquestador", "ag02"), ("orquestador", "general"), ("orquestador", "analista"),
            ("coordinador", "ag02"), ("coordinador", "sintesis"), ("ag01", "coordinador")} <= s


def test_exportar_grafo_html(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import exportar_grafo

    texto = exportar_grafo.html_grafo()
    assert texto.count('<pre class="mermaid">') == 4 and "r_hitl_desc" in texto and "c_hitl_dec" in texto
