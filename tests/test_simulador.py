"""Simulador de clientes (modelo simulado): conversaciones generadas y deformadas deben cumplir los invariantes."""
from autoland.chat import responder
from autoland.governance import conversaciones as conv
from autoland.governance.simulador import deformar, generar


def test_conversaciones_simuladas_cumplen_invariantes():
    hechos = conv.fuente_de_hechos()
    malos = [r for r in (conv.ejecutar(e, responder, f"simtest-{e['nombre']}", hechos) for e in generar(60, seed=3))
             if not r["ok"]]
    assert not malos, conv.reporte_md(malos, "Simulación con fallas")


def test_simulador_es_determinista_y_variado():
    a, b = generar(30, seed=5), generar(30, seed=5)
    assert a == b                                              # misma semilla, mismas conversaciones
    assert len({e["cat"] for e in a}) >= 4                     # cubre varios tipos de apertura
    import random
    assert deformar("¿qué autos tienen en Lima?", random.Random(1)) != ""
