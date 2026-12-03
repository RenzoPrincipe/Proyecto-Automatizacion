from fastapi.testclient import TestClient


def test_chat_endpoint():
    from autoland.api.main import app

    with TestClient(app) as c:
        assert c.get("/health").json()["ok"]
        assert "Motor Andino" in c.get("/").text and "/c/rueda-segura" in c.get("/").text  # portada
        assert "<textarea" in c.get("/c/motor-andino").text and c.get("/c/no-existe").status_code == 404
        r = c.post("/api/chat", json={"thread_id": "api-1", "mensaje": "/ayuda"}).json()
        assert r["mensajes"][0]["texto"].startswith("**Comandos**")
