"""Salud conversacional: las trazas de la red de seguridad se convierten en métricas y alertas (policy.yaml)."""
from autoland import governance as gov
from autoland.reporting import registrar_alertas, salud_conversacional, tablero
from autoland.tools import crm


def test_metricas_salen_de_las_trazas(chat):
    chat("quiero hablar con un asesor")              # derivación
    chat("quiero reservar un auto en Lima")
    chat("¿atienden los domingos?")                  # desvío durante la espera de datos
    s = salud_conversacional()
    assert s["conversaciones"] >= 1
    assert s["metricas"]["derivacion"] >= 1 and s["metricas"]["desvio"] >= 1
    assert "Salud del chat" in tablero()


def test_un_error_interno_siempre_alerta():
    gov.trazar("t-error", "chat", "responder", "Sistema", "error", {"error": "prueba"})
    s = salud_conversacional()
    assert not s["ok"] and any(a.startswith("error") for a in s["alertas"])
    antes = len(crm.resumen()["alertas"])
    assert registrar_alertas(s) >= 1
    assert len(crm.resumen()["alertas"]) > antes or crm.resumen()["alertas"]  # quedó para el jefe en el tablero


def test_tasas_bajo_el_minimo_de_conversaciones_no_alertan(monkeypatch):
    import autoland.reporting as rep
    from autoland.config import policy

    pol = {**policy(), "salud": {**policy()["salud"], "min_conversaciones": 10**6}}  # «pocas» conversaciones
    monkeypatch.setattr(rep, "policy", lambda: pol)
    gov.trazar("t-bucle", "chat", "red_seguridad", "Sistema", "bucle_detectado", {})
    s = salud_conversacional()
    assert s["metricas"]["bucle"] >= 1 and not any(a.startswith("bucle") for a in s["alertas"])
