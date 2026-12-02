from autoland.agents import extraccion as ex
from autoland.decision import decide_puntajes, decide_texto, ruta
from autoland.decision.politica import descuento_requiere_jefe, puede
from autoland.knowledge.pii import enmascarar


def test_extraccion_consulta_con_faltas():
    c = ex.reglas_consulta("kiero separar un tucsón en chilcayo con 10 x ciento de descuento x wsp")
    assert c["modelo"] == "Tucson" and c["sede"] == "Chiclayo" and c["descuento_pct"] == 10 and c["canal"] == "whatsapp"


def test_extraccion_solicitud():
    s = ex.reglas_solicitud("me llamo Luis Ramos, dni 31498743, gano 2800 soles, crédito para el Seltos, tengo 5 mil de inicial, a 4 años")
    assert s["dni"] == "31498743" and s["ingreso_mensual"] == 2800 and s["cuota_inicial"] == 5000 and s["plazo_meses"] == 48


def test_politica_y_permisos():
    assert descuento_requiere_jefe(8) and not descuento_requiere_jefe(5)
    assert puede("jefe", "autorizar_descuento") and not puede("cliente", "autorizar_descuento")


def test_compuerta_hitl():
    assert ruta("entidad", 0.9) == "auto" and ruta("entidad", 0.5) == "revision" and ruta("entidad", 0.1) == "escala"
    d = decide_puntajes("entidad", {"A": 5.0, "B": 0.0})
    assert d.opcion == "A" and d.p > 0.9


def test_intencion():
    assert decide_texto("intencion", "quiero financiar un auto en cuotas").opcion == "credito"


def test_pii():
    assert "[DNI]" in enmascarar("DNI 45781236") and "[EMAIL]" in enmascarar("a@b.com")
