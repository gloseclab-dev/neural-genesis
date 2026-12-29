from fastapi.testclient import TestClient
import sqlite3

from neural_genesis.api.app import app, Simulation
from neural_genesis.scientist.storage import ResearchStore


def test_sqlite_reopen_and_delete(tmp_path):
    path = tmp_path / "test.sqlite3"
    first = ResearchStore(path)
    first.put("discoveries", [("d1", {"tick": 10, "title": "Population increased"})])
    second = ResearchStore(path)
    assert second.export()["discoveries"][0]["tick"] == 10
    second.clear()
    assert not ResearchStore(path).export()["discoveries"]


def test_research_survives_app_restart():
    headers = {"host": "127.0.0.1:8000"}
    with TestClient(app, headers=headers) as client:
        client.post("/api/step")
        client.get("/api/research/storage")
    with TestClient(app, headers=headers) as client:
        stored = client.get("/api/research/storage").json()
        assert stored["lineage"]
        assert all("api_key" not in str(record) for rows in stored.values() for record in rows)
        assert client.request("DELETE", "/api/research/storage", json={"approved": False}).status_code == 422
        assert client.request("DELETE", "/api/research/storage", json={"approved": True}).status_code == 200
        assert not client.get("/api/research/storage").json()["lineage"]


def test_failed_write_can_be_retried(tmp_path, monkeypatch):
    store = ResearchStore(tmp_path / "retry.sqlite3")
    sim = Simulation(store)
    original = store.put
    def fail_once(kind, records):
        monkeypatch.setattr(store, "put", original)
        raise sqlite3.OperationalError("database locked")
    monkeypatch.setattr(store, "put", fail_once)
    try:
        sim.persist()
    except sqlite3.OperationalError:
        pass
    else:
        raise AssertionError("Expected a failed write")
    assert not sim.saved_lineage
    sim.persist()
    assert len(store.export()["lineage"]) == len(sim.observer.lineage)
