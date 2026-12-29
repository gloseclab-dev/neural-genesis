from fastapi.testclient import TestClient

from neural_genesis.api.app import app


def test_controls_and_validation():
    with TestClient(app, headers={"host": "127.0.0.1:8000"}) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/world").json()["stats"]["population"] == 100
        assert client.get("/api/organisms/1").json()["parent"] is None
        assert client.get("/api/organisms/999999").status_code == 404
        assert client.put("/api/config", json={"initial_population": 20, "max_population": 2}).status_code == 422
        assert client.put("/api/config", json={"provider": "openai"}).status_code == 422
        assert client.post("/api/speed", json={"speed": 100}).status_code == 422
        assert client.post("/api/step").json()["tick"] == 1
        client.post("/api/start")
        assert client.post("/api/step").status_code == 409
        client.post("/api/pause")
        assert client.post("/api/reset").json()["tick"] == 0
        assert client.get("/api/stats").json()["population"] == 100


def test_websocket_lifecycle():
    with TestClient(app, headers={"host": "127.0.0.1:8000"}) as client:
        with client.websocket_connect("/ws") as socket:
            assert socket.receive_json()["tick"] == 0
            client.post("/api/step")
            assert socket.receive_json()["tick"] == 1
        assert len(app.state.sim.clients) == 0
