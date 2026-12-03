"""INT-01…06 (art. 7.2: servicios reales desde la iteración 1): correo SMTP, servicio de entidades con portal y
webhook, documentos reales (PDF/imagen) y planificador de plazos con la hora real."""
import pytest
from conftest import textos
from fastapi.testclient import TestClient

from autoland import buzon, planificador
from autoland.tools import crm, documentos, mensajeria
from autoland.tools.pdf_texto import pdf_de_texto
from servicio_entidades import app as servicio

ANA = ("Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla en Trujillo con inicial de 20000 "
       "a 48 meses, adjunto dni_ana.txt y boleta_ana.txt")


class SMTPFalso:
    """Servidor SMTP de prueba: guarda lo que se envía (o falla si `caido`)."""
    enviados: list = []
    caido = False

    def __init__(self, host, port, timeout=None):
        if SMTPFalso.caido:
            raise OSError("conexión rechazada")

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        pass

    def login(self, u, p):
        pass

    def noop(self):
        return (250, b"ok")

    def send_message(self, msg):
        SMTPFalso.enviados.append(msg)


@pytest.fixture
def smtp(monkeypatch):
    SMTPFalso.enviados, SMTPFalso.caido = [], False
    monkeypatch.setenv("SMTP_HOST", "smtp.prueba.local")
    monkeypatch.setenv("SMTP_USER", "autoland@prueba.local")
    monkeypatch.setattr(mensajeria.smtplib, "SMTP", SMTPFalso)
    return SMTPFalso


@pytest.fixture
def entidades_limpias():
    servicio.reiniciar()
    yield
    servicio.reiniciar()


# ---------------- INT-01 · correo real ----------------
def test_la_reserva_pide_el_correo_y_la_propuesta_llega_por_correo(chat, smtp, monkeypatch):
    monkeypatch.setenv("CORREO_OBLIGATORIO", "1")
    r = chat("quiero reservar un Tucson en Lima")
    assert "correo" in textos(r) and "datos faltantes" in r["espera"]["descripcion"]
    r = chat("mi correo es ana.torres@correo.pe")
    assert "respuesta del cliente a la propuesta" in r["espera"]["descripcion"]
    asuntos = [m["Subject"] for m in smtp.enviados]
    assert all(m["To"] == "ana.torres@correo.pe" for m in smtp.enviados)
    assert any("Recibimos tu consulta" in a for a in asuntos) and any("propuesta" in a for a in asuntos)


def test_el_correo_dado_antes_sirve_para_el_credito(chat, smtp, monkeypatch):
    monkeypatch.setenv("CORREO_OBLIGATORIO", "1")
    chat("hola, mi correo es ana.torres@correo.pe")
    r = chat(ANA)
    assert r["desenlace"] == "Crédito aprobado"
    assert any("aprobado" in m["Subject"] for m in smtp.enviados)


def test_si_el_correo_falla_se_reintenta_y_se_alerta(chat, smtp, monkeypatch):
    smtp.caido = True
    chat("mi correo es ana.torres@correo.pe")
    r = chat("quiero reservar un Yaris en Piura")
    assert "No pudimos enviarte este mensaje por correo" in textos(r)
    assert any("No se pudo enviar el correo" in a["texto"] for a in crm.resumen()["alertas"])


def test_sin_smtp_configurado_el_correo_queda_en_la_bandeja_de_salida(chat, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "")
    chat("mi correo es luis@correo.pe")
    chat("quiero reservar un Yaris en Piura")
    from autoland.config import settings

    salida = (settings.runtime_dir / "outbox.jsonl").read_text(encoding="utf-8")
    assert '"estado": "sin_smtp"' in salida and "luis@correo.pe" in salida


# ---------------- INT-02 / INT-03 · servicio de entidades, portal y webhook ----------------
def test_el_servicio_de_entidades_exige_token():
    c = TestClient(servicio.app)
    assert c.post("/api/expedientes", json={"entidad": "Banco Andino", "expediente_id": "EXP-1", "datos": {}}).status_code == 401


def test_evaluador_aprueba_en_el_portal_y_el_webhook_reanuda_el_tramite(chat, entidades_limpias):
    portal = TestClient(servicio.app)
    for e in ("Banco Andino", "Financiera Norte", "Caja Moche", "Crédito Pacífico"):
        portal.post(f"/portal/entidades/{e}/modo", data={"modo": "manual"})
    r = chat(ANA)
    assert r["espera"] and "respuesta de" in r["espera"]["descripcion"]          # espera al evaluador humano
    html = portal.get("/portal").text
    assert "pendiente" in html and "45781236" not in html                         # el portal no muestra el DNI completo
    fila = servicio.db().execute("SELECT ack, expediente_id FROM expedientes WHERE estado='pendiente'").fetchone()
    portal.post(f"/portal/{fila['ack']}/decidir", data={"resultado": "aprobada"})   # el webhook a :8000 no llega en pruebas

    from autoland.api.main import app
    from autoland.tools import entidades

    api = TestClient(app)
    assert api.post("/api/entidades/respuesta", json={"expediente_id": fila["expediente_id"]},
                    headers={"X-Token": "otro"}).status_code == 401
    resp = api.post("/api/entidades/respuesta", json={"expediente_id": fila["expediente_id"], "entidad": "x"},
                    headers={"X-Token": entidades.token()})
    assert resp.status_code == 200 and resp.json()["mensajes"] >= 1
    tid = crm.expediente_por_id(fila["expediente_id"])["thread_id"]
    nuevos = api.get(f"/api/buzon/{tid}").json()
    assert nuevos["desenlace"] == "Crédito aprobado" and any("aprob" in m["texto"].lower() for m in nuevos["mensajes"])


def test_el_cliente_pregunta_mientras_evalua_la_entidad(chat, entidades_limpias):
    portal = TestClient(servicio.app)
    for e in ("Banco Andino", "Financiera Norte", "Caja Moche", "Crédito Pacífico"):
        portal.post(f"/portal/entidades/{e}/modo", data={"modo": "manual"})
    chat(ANA)
    chat("/avanzar 2d")
    r = chat("¿ya respondió el banco?")
    assert "sigue en evaluación" in textos(r) and r["espera"]
    r = chat("/avanzar 8d")                     # el tiempo ya esperado no se perdió al volver a consultar
    assert r["desenlace"] == "Seguimiento manual iniciado"


def test_servicio_de_entidades_caido_activa_los_reintentos(chat, monkeypatch):
    monkeypatch.setenv("ENTIDADES_URL", "http://127.0.0.1:9")   # nadie escucha
    r = chat(ANA)
    assert r["desenlace"] == "Derivado a gestión manual"


# ---------------- INT-04 · documentos reales ----------------
def _pdf(nombre_txt):
    return pdf_de_texto(open(documentos.DOCS_DIR / nombre_txt, encoding="utf-8").read().splitlines())


def test_credito_con_pdf_subidos_por_el_cliente(monkeypatch):
    monkeypatch.setenv("DOCUMENTOS_EJEMPLO", "0")      # como en producción: solo vale lo que sube el cliente
    from autoland.api.main import app

    api, tid = TestClient(app), "t-pdf-real"
    for archivo, txt in (("DNI Ana.pdf", "dni_ana.txt"), ("boleta marzo.pdf", "boleta_ana.txt")):
        r = api.post(f"/api/documentos/{tid}", files={"archivo": (archivo, _pdf(txt), "application/pdf")})
        assert r.status_code == 200
    r = api.post("/api/chat", json={"thread_id": tid, "mensaje": ANA.replace("dni_ana.txt y boleta_ana.txt",
                                                                             "DNI_Ana.pdf y boleta_marzo.pdf")})
    assert r.json()["desenlace"] == "Crédito aprobado"


def test_sin_ejemplos_un_documento_que_no_se_subio_no_existe(chat, monkeypatch):
    monkeypatch.setenv("DOCUMENTOS_EJEMPLO", "0")
    r = chat(ANA)
    assert r["espera"]["roles"] == ["analista"]          # no se pudo leer: lo revisa el analista (HITL)


def test_imagen_sin_ocr_pasa_al_analista(monkeypatch):
    monkeypatch.setattr(documentos, "tesseract_disponible", lambda: False)
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(buf, "PNG")
    documentos.guardar("t-img", "dni.png", buf.getvalue())
    with pytest.raises(documentos.DocumentoIlegible):
        documentos.leer("dni.png", "t-img")


def test_formatos_y_tamanos_invalidos_se_rechazan():
    from autoland.api.main import app

    api = TestClient(app)
    assert api.post("/api/documentos/t-x", files={"archivo": ("virus.exe", b"MZ", "application/octet-stream")}).status_code == 422
    assert api.post("/api/documentos/t-x", files={"archivo": ("vacio.pdf", b"", "application/pdf")}).status_code == 422
    assert documentos.nombre_seguro("../../etc/passwd.pdf") == "passwd.pdf"


# ---------------- INT-05 · planificador de plazos ----------------
def test_planificador_recuerda_y_vence_la_propuesta_con_la_hora_real(chat):
    from autoland.chat import _pendiente

    r = chat("quiero reservar un Tucson en Lima")
    assert "propuesta" in r["espera"]["descripcion"]
    tid = next(p["thread_id"] for p in planificador.pendientes() if p["tipo"] == "respuesta_propuesta")
    inicio = next(p["inicio"] for p in planificador.pendientes() if p["thread_id"] == tid)
    assert planificador.revisar(ahora=inicio + 11 * 3600) == 0                   # antes de las 12 h no pasa nada
    assert planificador.revisar(ahora=inicio + 12 * 3600 + 5) == 1               # recordatorio
    assert any("te quedan 12 horas" in m["texto"] for m in buzon.desde(tid))
    assert _pendiente(tid) is not None
    assert planificador.revisar(ahora=inicio + 24 * 3600 + 5) == 1               # vencimiento: se libera y cierra
    assert _pendiente(tid) is None and tid not in {p["thread_id"] for p in planificador.pendientes()}


def test_la_escala_de_demo_acelera_los_plazos(chat, monkeypatch):
    monkeypatch.setenv("PLAZOS_ESCALA", "60")       # 1 h del negocio = 1 minuto real
    chat("quiero reservar un Yaris en Piura")
    p = next(p for p in planificador.pendientes() if p["tipo"] == "respuesta_propuesta")
    assert planificador.revisar(ahora=p["inicio"] + 12 * 60 + 5) == 1


def test_esperas_sin_plazo_no_se_registran(chat):
    r = chat("quiero reservar un Corolla")                 # espera de datos: no tiene plazo
    assert r["espera"] and not any(p["tipo"] == "datos_reserva" for p in planificador.pendientes())


# ---------------- INT-06 · producción ----------------
def test_produccion_verifica_los_servicios_reales(monkeypatch):
    from autoland import produccion

    comps = produccion.verificar(cargar=False)["componentes"]
    assert {"correo", "entidades", "documentos", "plazos"} <= set(comps)
    assert comps["correo"]["estado"] == "degradado"          # sin SMTP_HOST
    assert comps["documentos"]["estado"] == "degradado"      # DOCUMENTOS_EJEMPLO=1 (pruebas)
    assert comps["entidades"]["estado"] == "ok"              # servicio dentro del proceso
    monkeypatch.setenv("ENTIDADES_URL", "http://127.0.0.1:9")
    assert produccion.verificar(cargar=False)["componentes"]["entidades"]["estado"] == "error"


def test_buzon_solo_devuelve_lo_nuevo():
    buzon.guardar("t-buzon", [{"agente": "A8", "texto": "uno"}, {"agente": "A8", "texto": "dos"}])
    todos = buzon.desde("t-buzon")
    assert [m["texto"] for m in todos] == ["uno", "dos"]
    assert [m["texto"] for m in buzon.desde("t-buzon", todos[0]["id"])] == ["dos"]


def test_planificador_no_aplica_un_plazo_de_una_espera_que_ya_cambio(chat):
    """Carrera hallada en el navegador: el jefe decide justo cuando vence su recordatorio de 4 h."""
    chat("quiero reservar un Tucson en Lima con 8% de descuento")
    chat("/rol jefe")
    chat("apruebo")                                                      # ahora espera al cliente (la propuesta)
    p = next(p for p in planificador.pendientes() if p["tipo"] == "respuesta_propuesta")
    planificador._db().execute("UPDATE plazos SET tipo='hitl_descuento', vistas=0 WHERE thread_id=?", (p["thread_id"],))
    assert planificador.revisar(ahora=p["inicio"] + 5 * 3600) == 0       # registro viejo: no reanuda, se corrige
    assert next(x for x in planificador.pendientes() if x["thread_id"] == p["thread_id"])["tipo"] == "respuesta_propuesta"
    assert not buzon.desde(p["thread_id"])
