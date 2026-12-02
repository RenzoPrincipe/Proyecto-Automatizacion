"""Verificación de producción: los respaldos se aceptan en desarrollo y se rechazan en producción."""
import pytest
from fastapi.testclient import TestClient

from autoland import produccion


def test_en_desarrollo_los_respaldos_se_reportan_pero_no_bloquean():
    r = produccion.verificar(cargar=False)
    assert r["entorno"] == "desarrollo" and not r["listo"]
    c = r["componentes"]
    assert c["llm"]["estado"] == "degradado"          # LLM_BACKEND=mock
    assert c["rag"]["estado"] == "degradado"          # RAG_BACKEND=keyword
    assert c["decision"]["estado"] == "degradado"     # DECISION_BACKEND=reglas
    assert c["crm"]["estado"] == "ok"
    produccion.exigir(r)                              # solo avisa


def test_en_produccion_no_arranca_con_respaldos(monkeypatch):
    monkeypatch.setenv("AUTOLAND_ENTORNO", "produccion")
    with pytest.raises(produccion.NoListoParaProduccion, match="llm"):
        produccion.exigir(produccion.verificar(cargar=False))

    from autoland.api.main import app

    with pytest.raises(produccion.NoListoParaProduccion):
        with TestClient(app):
            pass


def test_health_en_produccion_responde_503(monkeypatch):
    from autoland.api.main import app

    with TestClient(app) as c:                        # arranca en desarrollo
        assert c.get("/health").status_code == 200
        monkeypatch.setenv("AUTOLAND_ENTORNO", "produccion")
        r = c.get("/health")
        assert r.status_code == 503 and r.json()["componentes"]["llm"]["estado"] == "degradado"


def test_hf_sin_modelo_es_error(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BACKEND", "hf")
    for var in ("BASE_MODEL_DIR", "ADAPTER_DIR", "MERGED_MODEL_DIR"):
        monkeypatch.setenv(var, str(tmp_path / var))
    c = produccion.verificar(cargar=False)["componentes"]["llm"]
    assert c["estado"] == "error" and "download_model" in c["detalle"]


def test_cabezas_faltantes_es_error(monkeypatch, tmp_path):
    from autoland.config import Settings

    monkeypatch.setenv("DECISION_BACKEND", "auto")
    monkeypatch.setattr(Settings, "heads_dir", property(lambda self: tmp_path))
    c = produccion.verificar(cargar=False)["componentes"]["decision"]
    assert c["estado"] == "error" and "train_heads" in c["detalle"]


def test_ollama_mantiene_el_modelo_en_memoria(monkeypatch):
    from autoland import llm

    monkeypatch.delenv("OLLAMA_KEEP_ALIVE", raising=False)
    assert llm.keep_alive() == -1                       # por defecto: siempre cargado (evita 20-30 s de recarga)
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "30m")
    assert llm.keep_alive() == "30m"
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "600")
    assert llm.keep_alive() == 600
    assert llm.precargar() is False                     # backend mock: no hay nada que precargar
