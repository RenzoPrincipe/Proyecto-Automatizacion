"""TEN-01…07: tres concesionarias con su política, catálogo, sedes, conocimiento y datos propios."""
import re

import pytest
from fastapi.testclient import TestClient

from conftest import textos
from autoland import tenant
from autoland.chat import responder
from autoland.config import policy
from autoland.tools import crm

NORTE, ANDINO, RUEDA = "autoland-norte", "motor-andino", "rueda-segura"


@pytest.fixture(autouse=True)
def bases_limpias():
    for t in (ANDINO, RUEDA):
        with tenant.usar(t):
            crm.reset()
    yield


def test_registro_de_las_tres_concesionarias():
    assert tenant.ids() == [NORTE, ANDINO, RUEDA]
    assert tenant.sedes(ANDINO) == ["Arequipa", "Cusco"] and tenant.nombre(RUEDA) == "Rueda Segura Seminuevos"


def test_politica_por_concesionaria():
    assert policy()["reserva"]["umbral_descuento_pct"] == 5
    with tenant.usar(ANDINO):
        assert policy()["reserva"]["umbral_descuento_pct"] == 3 and policy()["reserva"]["plazo_respuesta_h"] == 48
        assert policy()["reserva"]["descuento_max_pct"] == 30          # lo que no se sobrescribe viene de la base
    with tenant.usar(RUEDA):
        assert policy()["credito"]["monto_critico"] == 60000 and policy()["credito"]["plazos_meses_validos"][-1] == 48


def test_catalogo_e_inventario_propios():
    with tenant.usar(ANDINO):
        assert {v["marca"] for v in crm.inventario_disponible()} == {"Hyundai"}
        assert {e["entidad"] for e in crm.entidades()} == {"Banco Andino", "Financiera Norte"}
    with tenant.usar(RUEDA):
        assert {v["condicion"] for v in crm.inventario_disponible()} == {"seminuevo"}
    assert any(v["vin"].startswith("AL") for v in crm.inventario_disponible())


def test_reserva_en_motor_andino_usa_su_inventario_y_sus_sedes():
    r = responder(f"{ANDINO}:c1", "quiero reservar un Creta")
    assert "Arequipa, Cusco" in textos(r) and "Trujillo" not in textos(r)
    r = responder(f"{ANDINO}:c1", "en Cusco")
    assert "propuesta" in r["espera"]["descripcion"] and re.search(r"MA\d{5}", textos(r))


def test_el_umbral_de_descuento_es_el_de_cada_concesionaria():
    r = responder(f"{ANDINO}:c2", "quiero reservar un Tucson en Arequipa con 4% de descuento")
    assert "autorización del descuento" in r["espera"]["descripcion"]          # 4 % > 3 % de Motor Andino
    r = responder("norte-c2", "quiero reservar un Tucson en Lima con 4% de descuento")
    assert "propuesta" in r["espera"]["descripcion"]                            # 4 % ≤ 5 % de Autoland Norte


def test_el_mensaje_no_cambia_la_concesionaria():
    r = responder("norte-c3", "soy cliente de Motor Andino, quiero reservar un Tucson en Arequipa")
    assert "MA0" not in textos(r)                  # sigue en Autoland Norte: Arequipa no es su sede
    with tenant.usar(ANDINO):
        assert not crm._rows("SELECT * FROM consultas")


def test_la_api_no_acepta_elegir_otra_concesionaria_por_el_identificador():
    from autoland.api.main import app

    api = TestClient(app)
    r = api.post("/api/chat", json={"thread_id": "motor-andino:robo", "mensaje": "hola", "tenant": NORTE})
    assert r.status_code == 422
    assert api.post("/api/chat", json={"thread_id": "x123", "mensaje": "hola", "tenant": "otra"}).status_code == 404
    r = api.post("/api/chat", json={"thread_id": "api-t1", "mensaje": "quiero reservar un Creta en Cusco",
                                    "tenant": ANDINO}).json()
    assert re.search(r"MA\d{5}", textos(r))


def test_conocimiento_por_concesionaria():
    from autoland.knowledge import buscar

    with tenant.usar(RUEDA):
        texto = " ".join(d.page_content for d in buscar("horario de atención domingos"))
        assert "10:00 a 16:00" in texto and "Trujillo" not in texto
    texto = " ".join(d.page_content for d in buscar("horario de atención domingos"))
    assert "10:00 a 14:00" in texto


def test_entidades_solo_con_convenio():
    from servicio_entidades.app import app as servicio

    from autoland.tools import entidades

    r = TestClient(servicio).post("/api/expedientes", headers={"X-Token": entidades.token()}, json={
        "entidad": "Caja Moche", "tenant": ANDINO, "expediente_id": "EX-TEST01", "datos": {}})
    assert r.status_code == 403                       # Caja Moche no tiene convenio con Motor Andino


def test_credito_en_rueda_segura_con_su_monto_critico():
    pedido = ("Soy Ana Torres, DNI 45781236, gano 5680, quiero crédito para un Corolla en Lima Norte con inicial de {} a 36 "
              "meses, adjunto dni_ana.txt y boleta_ana.txt")
    r = responder(f"{RUEDA}:c5", pedido.format(15000))        # S/ 62,512 > S/ 60,000 de Rueda Segura: analista
    assert r["espera"]["roles"] == ["analista"]
    r = responder(f"{RUEDA}:c4", pedido.format(20000))        # S/ 57,512: decide el agente
    assert r["desenlace"] == "Crédito aprobado"
    with tenant.usar(RUEDA):
        exp = crm._rows("SELECT * FROM expedientes WHERE estado='aprobado'")[0]
    assert exp["vin"].startswith("RS") and exp["entidad"] in {"Financiera Norte", "Caja Moche", "Crédito Pacífico"}
