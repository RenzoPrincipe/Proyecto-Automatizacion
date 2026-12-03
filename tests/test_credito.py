from conftest import textos

ANA = ("Soy Ana Torres, DNI 45781236, gano 5680 soles, quiero crédito para un Corolla en Trujillo con inicial de 20000 "
       "a 48 meses, adjunto dni_ana.txt y boleta_ana.txt")


def test_credito_aprobado(chat):
    r = chat(ANA)
    assert r["desenlace"] == "Crédito aprobado"


def test_duplicado(chat):
    chat(ANA)
    from autoland.chat import responder

    r = responder("otro-hilo", ANA)
    assert r["desenlace"] == "Duplicado detectado: sin cambios"


def test_documento_adicional(chat):
    r = chat(ANA.replace(" y boleta_ana.txt", ""))
    assert "boleta" in textos(r)
    r = chat("aquí está boleta_ana.txt")
    assert r["desenlace"] == "Crédito aprobado"


def test_documento_no_llega_escala(chat):
    chat(ANA.replace(" y boleta_ana.txt", ""))
    r = chat("/avanzar 3d")
    assert r["desenlace"] == "Expediente escalado al asesor"


def test_reintentos_agotados(chat, monkeypatch):
    monkeypatch.setenv("ENTIDAD_API_FALLA", "1")
    r = chat(ANA)
    assert r["desenlace"] == "Derivado a gestión manual"


def test_sin_entidad_elegible_requiere_analista(chat):
    r = chat("soy Luis Quispe dni 70214589 gano 1980, crédito para un Frontier seminuevo en Piura inicial 10 mil a 60 meses, "
             "adjunto dni_luis.txt y boleta_luis.txt")
    assert r["espera"]["roles"] == ["analista"]
    chat("/rol analista")
    r = chat("Caja Moche")
    assert r["desenlace"] in {"Crédito rechazado", "Crédito aprobado"}


def test_vehiculo_no_disponible(chat):
    r = chat("soy Rosa Chavez dni 41239870 gano 4000, crédito para un Hilux en Lima inicial 50 mil a 36 meses, adjunto dni_rosa.txt")
    assert r["desenlace"] == "Solicitud cerrada: vehículo no disponible"


def test_fallo_del_orquestador_deriva_a_gestion_manual(chat, monkeypatch):
    """CRE · BPMN «Fallo del orquestador»: el analista gestiona el expediente a mano (hallado en la validación SDD)."""
    monkeypatch.setenv("ORQUESTADOR_FALLA", "1")
    r = chat(ANA)
    assert r["desenlace"] == "Derivado a gestión manual" and "analista" in textos(r).lower()


def test_fallo_de_extraccion_pasa_al_analista(chat, monkeypatch):
    """CRE-05: si la extracción de un documento falla, el analista corrige los datos (HITL)."""
    monkeypatch.setenv("EXTRACCION_FALLA", "1")
    r = chat(ANA)
    assert r["espera"] and r["espera"]["descripcion"] == "el analista corrige los datos"


def test_entidad_sin_respuesta_en_10_dias_inicia_seguimiento_manual(chat, monkeypatch):
    """CRE-09: a los [credito.espera_entidad_dias] días sin respuesta de la entidad, el analista sigue el caso a mano."""
    from autoland.tools import crm, entidades

    monkeypatch.setattr(entidades, "consultar_respuesta", lambda entidad, exp: None)  # la entidad no responde
    r = chat(ANA)
    assert r["espera"] and "respuesta de" in r["espera"]["descripcion"]
    r = chat("/avanzar 4d")
    assert r["espera"] and not r.get("desenlace")                        # antes del plazo: sigue esperando
    r = chat("/avanzar 6d")                                               # 10 días en total
    assert r["desenlace"] == "Seguimiento manual iniciado"
    assert "seguimiento" in textos(r)
    assert any(a["destino"] == "analista" and "10 días" in a["texto"] for a in crm.resumen()["alertas"])


def test_pide_sede_y_muestra_el_precio_antes_de_la_inicial(chat):
    """CRE-01 y CRE-11: la solicitud pide la sede y el cliente ve el precio de lista (del CRM) antes de la inicial."""
    r = chat("Soy Ana Torres quiero crédito para un Corolla")
    t = textos(r)
    assert "sede preferida" in t and "Precio de lista del Corolla" in t and "seminuevo US$ 20,670" in t
    assert "solo lo tenemos seminuevo" in t and "nuevo o seminuevo" not in t   # el Corolla solo hay seminuevo


def test_modelo_en_dos_condiciones_pregunta_cual(chat):
    r = chat("Soy Luis Quispe, quiero crédito para un Frontier")
    t = textos(r)
    assert "nuevo o seminuevo" in t and "nuevo US$" in t and "seminuevo US$" in t


def test_sin_unidad_en_la_sede_avisa_cual_se_usa(chat):
    """CRE-12: no hay Corolla en Lima: se toma la unidad de otra sede y se avisa (nunca en silencio)."""
    r = chat(ANA.replace("en Trujillo", "en Lima"))
    t = textos(r)
    assert "En Lima no tenemos el Corolla seminuevo" in t and r["desenlace"] == "Crédito aprobado"


def test_la_unidad_sale_de_la_sede_preferida(chat):
    from autoland.tools import crm

    chat(ANA.replace("en Trujillo", "en Chiclayo"))
    exp = crm._rows("SELECT vin FROM expedientes ORDER BY creado DESC LIMIT 1")[0]
    assert crm.vehiculo(exp["vin"])["sede"] == "Chiclayo"
