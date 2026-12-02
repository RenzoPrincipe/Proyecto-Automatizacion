"""Desvíos durante una espera de datos: el cliente pregunta otra cosa o cancela en vez de dar el dato pedido.

Caso real (2026-12-02): «¿qué autos están disponibles en Trujillo?» entraba a AG-01, que pedía el modelo y respondía
lo mismo a todo lo demás («¿en qué ciudades tienen sedes?», «hola») sin salida.
"""
from conftest import textos

from autoland.graphs import desvio


def agentes(r):
    return [m["agente"] for m in r["mensajes"]]


def test_falta_el_modelo_y_ofrece_lo_disponible_en_la_sede(chat):
    r = chat("quiero reservar un auto en Trujillo")
    assert r["espera"]["descripcion"] == "datos faltantes del cliente"
    assert "En Trujillo tenemos disponibles:" in textos(r)  # A1 lista los modelos del CRM en esa sede


def test_pregunta_durante_la_espera_la_responde_el_asistente_y_la_reserva_sigue(chat):
    chat("quiero reservar un auto en Trujillo")
    r = chat("¿cuál es el horario de atención?")
    assert "Asistente" in agentes(r) and "lunes a sábado" in textos(r)
    assert "sigue en pausa" in textos(r) and "el modelo que te interesa" in textos(r)
    assert r["espera"]["descripcion"] == "datos faltantes del cliente"  # no se perdió el trámite
    r = chat("hola")
    assert "Asistente" in agentes(r) and r["espera"]["descripcion"] == "datos faltantes del cliente"
    r = chat("el Yaris")  # ahora sí responde a la espera: la reserva continúa con la sede ya dada
    assert "sigue en pausa" not in textos(r) and "Trujillo" in textos(r)


def test_cancelar_durante_la_espera(chat):
    chat("quiero reservar un auto en Trujillo")
    r = chat("mejor cancela, ya no quiero")
    assert "dejé sin efecto tu consulta de reserva" in textos(r) and not r["espera"]


def test_credito_pregunta_y_cancelar(chat):
    r = chat("quiero solicitar un crédito vehicular para un Toyota Yaris")
    assert r["espera"]["descripcion"] == "datos faltantes de la solicitud"
    r = chat("¿qué horario tienen?")
    assert "Asistente" in agentes(r) and "solicitud de crédito sigue en pausa" in textos(r)
    r = chat("cancelar")
    assert "dejé sin efecto tu solicitud de crédito" in textos(r) and not r["espera"]


def test_reglas_del_desvio():
    assert desvio.clasificar("olvídalo", con_datos=False) == "cancelar"
    assert desvio.clasificar("¿tienen sedes en Piura?", con_datos=False) == "pregunta"
    assert desvio.clasificar("el Yaris", con_datos=True) is None
    assert desvio.clasificar("listo", con_datos=False, completo=True) is None  # un asesor completó los datos
    assert desvio.aporto({"sede": "Lima"}, {"sede": "Lima"}, ("sede",)) is False
    assert desvio.aporto({"documentos": ["dni.txt"]}, {"documentos": ["dni.txt"]}, ("documentos",)) is False
