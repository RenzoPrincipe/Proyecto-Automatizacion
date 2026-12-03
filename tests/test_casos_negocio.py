"""Catálogo de casos de negocio (docs/sdd/iteracion-1/casos_de_negocio.md): A1–A16 y C1–C4."""
import re

from conftest import textos
from autoland import postventa
from autoland.agents.extraccion import extraer_documento, reglas_solicitud
from autoland.decision.politica import cuota_mensual
from autoland.tools import crm


def _reservar_y_confirmar(chat):
    chat("quiero reservar un Yaris en Piura")
    r = chat("sí, confirmo")
    return re.search(r"RS-[0-9A-F]{6}", textos(r)).group(0)


def test_a1_una_pregunta_no_confirma_la_propuesta(chat):
    chat("quiero reservar un Yaris en Piura")
    r = chat("¿incluye el SOAT?")
    assert "propuesta" in r["espera"]["descripcion"]
    assert crm._rows("SELECT estado FROM consultas ORDER BY creado DESC LIMIT 1")[0]["estado"] == "propuesta_enviada"


def test_a2_cambio_de_modelo_libera_la_unidad_anterior(chat):
    chat("quiero reservar un Yaris en Piura")
    chat("mejor quiero el Tucson")
    assert crm.vehiculo("AL00002")["estado"] == "disponible"           # el Yaris quedó libre
    assert {"liberada", "propuesta_enviada"} <= {f["estado"] for f in crm._rows("SELECT estado FROM consultas")}


def test_a3_contraoferta_dentro_del_umbral_se_aplica(chat):
    chat("quiero reservar un Yaris en Piura")                          # seminuevo US$ 14,740
    r = chat("te doy 14200 dólares")                                    # 3.7 % ≤ 5 %: lo aplica el sistema
    assert "propuesta" in r["espera"]["descripcion"] and "14,195" in textos(r).replace(".", ",")


def test_a4_a5_inicial_debe_estar_entre_el_minimo_y_el_precio():
    from autoland.graphs.credito import _inicial_invalida

    base = {"modelo": "Corolla", "condicion": "seminuevo"}             # S/ 77,512
    assert "menor que el precio" in _inicial_invalida({**base, "cuota_inicial": 80000})
    assert "al menos S/ 7,751" in _inicial_invalida({**base, "cuota_inicial": 5000})
    assert _inicial_invalida({**base, "cuota_inicial": 20000}) is None


def test_a6_entidad_pedida_no_elegible_se_explica(chat):
    r = chat("Soy Ana Torres, DNI 45781236, gano 5680, quiero crédito con Caja Moche para un Corolla en Trujillo con "
             "inicial de 20000 a 72 meses, adjunto dni_ana.txt y boleta_ana.txt")   # Caja Moche: plazo máx. 48
    assert "Caja Moche no puede evaluar esta solicitud" in textos(r)


def test_a10_estado_por_codigo_de_otra_conversacion(chat):
    cid = _reservar_y_confirmar(chat)
    from autoland.chat import responder

    r = responder("otra-conversacion", f"hola, ¿cómo va mi reserva {cid}?")
    assert cid in textos(r) and "confirmada" in textos(r) and r.get("espera") is None


def test_a13_anular_libera_la_unidad_y_solo_desde_su_conversacion(chat):
    cid = _reservar_y_confirmar(chat)
    from autoland.chat import responder

    r = responder("intruso", f"anula la reserva {cid}")
    assert "solo se anulan las reservas hechas aquí" in textos(r)
    assert crm.vehiculo("AL00002")["estado"] == "reservado"
    r = chat("ya no quiero la reserva, anúlala")
    assert "anulé tu reserva" in textos(r) and crm.vehiculo("AL00002")["estado"] == "disponible"
    assert crm._rows("SELECT estado FROM consultas WHERE id=?", (cid,))[0]["estado"] == "anulada"


def test_a14_simulacion_con_cifras_del_crm():
    texto = postventa.simulacion("¿cuánto pagaría al mes por un Corolla a 48 meses con 20 mil de inicial?")
    monto = crm.precio("Corolla", "seminuevo")["precio_pen"] - 20000
    andino = next(e for e in crm.entidades() if e["entidad"] == "Banco Andino")
    assert f"S/ {cuota_mensual(monto, float(andino['tasa_anual']), 48):,.0f}" in texto
    assert postventa.simulacion("¿cuánto pagaría? mi DNI es 45781236") is None     # con datos personales: es trámite


def test_a16_que_sigue_sin_reserva_no_responde_por_inventar(chat):
    assert postventa.siguientes_pasos("¿y ahora qué sigue?", "sin-reservas") is None


def test_c1_carne_de_extranjeria():
    assert reglas_solicitud("tengo carné de extranjería 001234567 y gano 3000")["dni"] == "001234567"
    assert reglas_solicitud("mi celular es 987654321")["dni"] is None              # 9 dígitos sueltos: no es documento
    doc = extraer_documento("CARNÉ DE EXTRANJERÍA\nCE: 001234567\nApellidos: PÉREZ ROJAS\nNombres: MARÍA JOSÉ")
    assert doc["tipo"] == "dni" and doc["dni"] == "001234567"


def test_c2_independiente_con_recibos_o_declaracion():
    recibo = extraer_documento("RECIBO POR HONORARIOS ELECTRÓNICO\nDNI: 45781236\nTotal neto recibido: S/ 4,000.00")
    assert recibo["tipo"] == "boleta" and recibo["ingreso_neto"] == 4000
    ddjj = extraer_documento("DECLARACIÓN JURADA ANUAL - RENTA\nDNI: 45781236\nRenta neta anual: S/ 60,000.00")
    assert ddjj["tipo"] == "boleta" and ddjj["ingreso_neto"] == 5000


def test_c3_parte_de_pago_alerta_al_asesor(chat):
    r = chat("¿reciben mi carro usado como parte de pago?")
    assert "asesor" in textos(r) and any("parte de pago" in a["texto"] for a in crm.resumen()["alertas"])
