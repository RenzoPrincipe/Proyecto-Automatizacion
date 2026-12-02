from fastapi.testclient import TestClient


def test_chat_endpoint():
    from autoland.api.main import app

    with TestClient(app) as c:
        assert c.get("/health").json()["ok"]
        assert "<textarea" in c.get("/").text
        r = c.post("/api/chat", json={"thread_id": "api-1", "mensaje": "/ayuda"}).json()
        assert r["mensajes"][0]["texto"].startswith("**Comandos**")
