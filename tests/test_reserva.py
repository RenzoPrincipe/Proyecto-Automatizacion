from conftest import textos


def test_reserva_confirmada_con_descuento_aprobado(chat):
    r = chat("Hola, quiero reservar un Tucson en Trujillo con 8% de descuento")
    assert r["espera"]["roles"] == ["jefe"]
    r = chat("apruebo")  # el cliente no puede aprobar
    assert r["espera"]["roles"] == ["jefe"]
    chat("/rol jefe")
    r = chat("apruebo")
    assert "Precio final" in textos(r) and "8 %" in textos(r)
    chat("/rol cliente")
    r = chat("sí, confirmo")
    assert r["desenlace"] == "Reserva confirmada"


def test_descuento_rechazado_aplica_umbral(chat):
    chat("quiero separar un Rio en Chiclayo con 15% de descuento")
    chat("/rol jefe")
    r = chat("rechazo")
    assert "5 %" in textos(r)


def test_datos_faltantes_y_continuacion(chat):
    r = chat("quiero reservar un Corolla")
    assert "sede preferida" in textos(r)
    r = chat("en Piura")
    assert "Precio final" in textos(r)


def test_sin_stock_propone_alternativa(chat):
    r = chat("quiero reservar el Mazda 3 en Lima")
    assert "alternativa" in textos(r).lower()


def test_recordatorio_y_vencimiento(chat):
    chat("quiero reservar un Kicks en Lima")
    r = chat("/avanzar 12h")
    assert "te quedan 12 horas" in textos(r)
    r = chat("/avanzar 12h")
    assert r["desenlace"] == "Consulta cerrada: reserva liberada"


def test_vehiculo_reservado_por_otro(chat, monkeypatch):
    from autoland.tools import crm

    monkeypatch.setattr(crm, "bloquear", lambda vin, cid: False)  # otro cliente ganó el bloqueo atómico
    r = chat("quiero reservar un Seltos en Lima")
    assert r["desenlace"] == "Consulta cerrada: vehículo reservado por otro cliente", r


def test_bloqueo_atomico_concurrente():
    import concurrent.futures as cf

    from autoland.tools import crm

    vin = crm.inventario_disponible()[0]["vin"]
    with cf.ThreadPoolExecutor(8) as ex:
        ganadores = sum(ex.map(lambda i: crm.bloquear(vin, f"C{i}"), range(8)))
    assert ganadores == 1


def test_fallo_disponibilidad_va_al_asesor(chat, monkeypatch):
    monkeypatch.setenv("DISPONIBILIDAD_FALLA", "1")
    r = chat("quiero reservar un Yaris en Trujillo")
    assert "asesor" in r["espera"]["roles"]
    monkeypatch.setenv("DISPONIBILIDAD_FALLA", "0")
    chat("/rol asesor")
    r = chat("disponible AL00001")
    assert "Precio final" in textos(r)


def test_fallo_del_orquestador_deriva_a_atencion_manual(chat, monkeypatch):
    """RES-12 · BPMN «Fallo del orquestador»: el asesor atiende a mano (hallado en la validación SDD)."""
    monkeypatch.setenv("ORQUESTADOR_FALLA", "1")
    r = chat("Hola, quiero reservar un Tucson en Lima")
    assert r["desenlace"] == "Derivado a atención manual" and "asesor" in textos(r).lower()
