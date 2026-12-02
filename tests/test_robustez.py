"""Robustez del chat de punta a punta: cada escenario de la batería (y cada caso de regresión del simulador) debe
cumplir sus expectativas y los invariantes globales (ver autoland.governance.conversaciones)."""
import itertools

import pytest

from autoland.chat import responder
from autoland.governance import conversaciones as conv

_ids = itertools.count()


@pytest.fixture(scope="module")
def hechos():
    return conv.fuente_de_hechos()


@pytest.mark.parametrize("esc", conv.todos(), ids=lambda e: e["nombre"])
def test_escenario(esc, hechos):
    r = conv.ejecutar(esc, responder, f"rob-{esc['nombre']}-{next(_ids)}", hechos)
    assert r["ok"], conv.reporte_md([r], esc["nombre"])
