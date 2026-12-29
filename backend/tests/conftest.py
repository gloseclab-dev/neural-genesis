import pytest


@pytest.fixture(autouse=True)
def isolated_research_store(monkeypatch, tmp_path):
    monkeypatch.setenv("NEURAL_GENESIS_RESEARCH_DB", str(tmp_path / "research.sqlite3"))
