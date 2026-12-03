"""TEN-06 · DEM-01…03: sesiones del personal, bandeja HITL, CRM por concesionaria, portal del cliente y comandos."""
import pytest
from fastapi.testclient import TestClient

from conftest import textos
from autoland import identidad, tenant
from autoland.chat import responder

CLAVE = "clave-de-prueba-123"


@pytest.fixture(scope="module", autouse=True)
def usuarios():
    for t in tenant.ids():
        for rol in ("asesor", "jefe", "analista", "admin"):
            identidad.crear_usuario(f"{rol}@{t}", t, f"{rol} {t}", rol, CLAVE)


def _entrar(usuario: str) -> TestClient:
    from autoland.api.main import app

    c = TestClient(app)
    r = c.post("/backoffice/login", data={"usuario": usuario, "clave": CLAVE}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/backoffice"
    return c


def test_contrasenas_cifradas_y_login():
    from autoland.api.main import app

    fila = identidad._db().execute("SELECT hash, sal FROM usuarios WHERE usuario='jefe@autoland-norte'").fetchone()
    assert CLAVE not in fila["hash"] and len(fila["hash"]) == 64
    assert identidad.autenticar("jefe@autoland-norte", "otra") is None
    r = TestClient(app).post("/backoffice/login", data={"usuario": "jefe@autoland-norte", "clave": "mala"},
                             follow_redirects=False)
    assert "error=1" in r.headers["location"]
    assert TestClient(app).get("/api/bo/yo").status_code == 401                     # sin sesión
    assert identidad.verificar("falso.firma") is None


def test_el_jefe_aprueba_el_descuento_desde_la_bandeja():
    r = responder("bo-cliente-1", "quiero reservar un Tucson en Lima con 8% de descuento")
    assert "autorización del descuento" in r["espera"]["descripcion"]
    asesor = _entrar("asesor@autoland-norte")
    item = next(f for f in asesor.get("/api/bo/bandeja").json() if f["thread_id"] == "bo-cliente-1")
    assert item["tipo"] == "hitl_descuento" and not item["puedo"] and "45781236" not in item["resumen"]
    assert asesor.post("/api/bo/bandeja/bo-cliente-1", json={"texto": "apruebo"}).status_code == 403
    jefe = _entrar("jefe@autoland-norte")
    r = jefe.post("/api/bo/bandeja/bo-cliente-1", json={"texto": "apruebo"}).json()
    assert "autorizó" in " ".join(m["texto"] for m in r["mensajes"]) and not r["sigue_esperando"]
    assert not any(f["thread_id"] == "bo-cliente-1" for f in jefe.get("/api/bo/bandeja").json())
    from autoland import governance as gov

    assert gov.consulta("SELECT COUNT(*) n FROM trazas WHERE evento='decision_humana'")[0]["n"] >= 1


def test_un_usuario_no_decide_tramites_de_otra_concesionaria():
    responder("bo-cliente-2", "quiero reservar un Tucson en Lima con 8% de descuento")
    jefe_andino = _entrar("jefe@motor-andino")
    assert not any(f["thread_id"] == "bo-cliente-2" for f in jefe_andino.get("/api/bo/bandeja").json())
    assert jefe_andino.post("/api/bo/bandeja/bo-cliente-2", json={"texto": "apruebo"}).status_code == 404
    assert all(v["vin"].startswith("MA") for v in jefe_andino.get("/api/bo/inventario").json())


def test_creditos_con_dni_enmascarado_y_permisos_del_tablero_y_analista():
    responder("bo-cliente-3", "Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla en Trujillo "
                              "con inicial de 20000 a 48 meses, adjunto dni_ana.txt y boleta_ana.txt")
    analista = _entrar("analista@autoland-norte")
    exps = analista.get("/api/bo/expedientes").json()
    assert exps and all("45781236" not in str(e) for e in exps) and exps[0]["dni"].startswith("****")
    assert "Tablero" in analista.get("/api/bo/tablero").json()["tablero"]
    admin = _entrar("admin@autoland-norte")
    assert admin.post("/api/bo/analista", json={"pregunta": "¿cómo van las reservas?"}).status_code == 403


def test_portal_del_cliente_muestra_tramites_y_avisos():
    from autoland.api.main import app

    api = TestClient(app)
    api.post("/api/chat", json={"thread_id": "portal-1", "mensaje": "quiero reservar un Yaris en Piura", "tenant": "autoland-norte"})
    j = api.get("/api/tramites/portal-1?t=autoland-norte").json()
    assert any("Yaris" in t for t in j["tramites"]) and j["notificaciones"]
    assert api.get("/api/tramites/portal-1?t=motor-andino").json()["tramites"] == []   # otra concesionaria: nada


def test_comandos_de_prueba_bloqueados_fuera_de_las_pruebas(monkeypatch, chat):
    monkeypatch.setenv("PERMITIR_COMANDOS_PRUEBA", "0")
    r = chat("/rol jefe")
    assert "solo para las pruebas" in textos(r)
    r = chat("/avanzar 24h")
    assert "solo para las pruebas" in textos(r)
