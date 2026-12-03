"""TEN-04 · DA-10: ningún dato cruza concesionarias, por ninguna vía de acceso."""
import re

import pytest
from fastapi.testclient import TestClient

from conftest import textos
from autoland import buzon, governance as gov, postventa, tenant
from autoland.chat import responder
from autoland.tools import crm, documentos

A, B = "motor-andino", "rueda-segura"


@pytest.fixture(autouse=True)
def datos_en_a():
    for t in (A, B):
        with tenant.usar(t):
            crm.reset()
    r = responder(f"{A}:cliente", "quiero reservar un Creta en Cusco")
    responder(f"{A}:cliente", "sí, confirmo")
    codigo = re.search(r"RS-[0-9A-F]{6}", textos(responder(f"{A}:cliente", "¿cómo va mi reserva?"))).group(0)
    assert r
    yield codigo


def test_crm_separado(datos_en_a):
    with tenant.usar(B):
        assert not crm._rows("SELECT * FROM consultas") and not crm.reserva_confirmada(f"{A}:cliente")
    with tenant.usar(A):
        assert crm._rows("SELECT * FROM consultas WHERE id=?", (datos_en_a,))


def test_estado_por_codigo_no_cruza(datos_en_a):
    with tenant.usar(B):
        assert "No encontré el código" in postventa.estado(f"¿cómo va mi reserva {datos_en_a}?", f"{B}:otro")
    r = responder(f"{B}:curioso", f"anula la reserva {datos_en_a}")
    assert "anulé" not in textos(r)
    with tenant.usar(A):
        assert crm._rows("SELECT estado FROM consultas WHERE id=?", (datos_en_a,))[0]["estado"] == "confirmada"


def test_trazas_y_decisiones_separadas():
    with tenant.usar(B):
        assert not gov.consulta("SELECT * FROM trazas WHERE thread_id LIKE ?", (f"{A}:%",))
    with tenant.usar(A):
        assert gov.consulta("SELECT * FROM trazas WHERE thread_id LIKE ?", (f"{A}:%",))


def test_buzon_y_documentos_separados():
    with tenant.usar(A):
        buzon.guardar(f"{A}:cliente", [{"agente": "A8", "texto": "solo para A"}])
    with tenant.usar(B):
        assert not buzon.desde(f"{A}:cliente")
    documentos.guardar(f"{A}:cliente", "dni.pdf", b"%PDF-1.4 prueba")
    with pytest.raises(FileNotFoundError):
        documentos.ruta("dni.pdf", f"{B}:cliente")


def test_reportes_y_analista_solo_ven_su_concesionaria(datos_en_a):
    from autoland.agents import analista
    from autoland.reporting import tablero

    with tenant.usar(B):
        assert "confirmada" not in tablero().lower() or "0" in tablero()
        filas = analista.consultas_agrupadas.invoke({"por": "estado"})
        assert not filas                                       # B no tiene consultas
    with tenant.usar(A):
        assert analista.consultas_agrupadas.invoke({"por": "estado"})


def test_webhook_solo_busca_en_la_concesionaria_indicada():
    from autoland.api.main import app
    from autoland.tools import entidades

    with tenant.usar(A):
        crm.registrar_expediente("clave-a", f"{A}:cliente", {"dni": "45781236", "nombre": "Ana", "modelo": "Creta",
                                                            "monto_financiar": 50000, "plazo_meses": 36})
        eid = crm._rows("SELECT id FROM expedientes")[0]["id"]
    api = TestClient(app)
    r = api.post("/api/entidades/respuesta", headers={"X-Token": entidades.token()},
                 json={"expediente_id": eid, "tenant": B})
    assert r.status_code == 404                               # el expediente de A no existe para B
