import asyncio
import queue
import threading

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from neural_genesis.api.app import app
from neural_genesis.scientist.observer import Observer, distribution, diversity
from neural_genesis.scientist.experiments import (ExperimentSpec, Experiments, compare,
                                                  markdown_report, report, run_worker)
from neural_genesis.simulation.world import Config, World


def test_observer_lineage_and_discoveries():
    world = World(Config(initial_population=2, max_population=4, max_resources=0, provider="mock"))
    observer = Observer(world)
    world.organisms[0].energy = 100
    world.step()
    observer.observe(world)
    child = world.organisms[-1]
    tree = observer.tree(child.id)
    assert any(r["id"] == child.parent for r in tree)
    assert observer.lineage[child.id]["weight_mutations"] is not None
    world.organisms[0].energy = 0.000001
    for _ in range(10):
        world.step()
        observer.observe(world)
    assert observer.lineage[1]["death_tick"] is not None
    observations = observer.analyze()["discoveries"]
    assert all(d["timestamp"] and d["window"] and d["sample_size"] for d in observations)
    assert any(d["kind"] == "deaths" for d in observations)


def test_empty_statistics():
    assert distribution([])["mean"] is None
    assert diversity([])["mean_distance"] is None
    world = World(Config(initial_population=0))
    assert Observer(world).analyze()["discoveries"][0]["kind"] == "empty"


def test_experiment_limits_and_reproducibility():
    with pytest.raises(ValidationError):
        ExperimentSpec(ticks=1001)
    with pytest.raises(ValidationError):
        ExperimentSpec(seeds=[1, 1])
    spec = ExperimentSpec(ticks=10, seeds=[42], baseline={"population": 3}, experimental={"population": 3})
    def execute():
        output = queue.Queue()
        run_worker(spec.model_dump(), output, threading.Event())
        while True:
            kind, value = output.get_nowait()
            if kind == "complete":
                return value
    a, b = execute(), execute()
    assert a == b
    assert compare(a)["population"]["mean_difference"] == 0
    assert compare(a)["population"]["standard_error"] is None
    jobs = Experiments()
    job = jobs.propose(spec)
    job.update(status="complete", results=a, comparison=compare(a))
    result = report(job)
    assert result["observations"] == a
    assert "Measured Results" in markdown_report(result)


def test_worker_cancellation():
    signal, output = threading.Event(), queue.Queue()
    signal.set()
    run_worker(ExperimentSpec(ticks=10).model_dump(), output, signal)
    assert output.get_nowait()[0] == "cancelled"


def test_isolated_process_and_approval():
    async def run():
        from neural_genesis.api.app import Simulation
        sim = Simulation()
        before = sim.world.snapshot()
        job = sim.experiments.propose(ExperimentSpec(ticks=10, seeds=[1],
            baseline={"population": 2}, experimental={"population": 2}))
        assert job["status"] == "awaiting_approval" and sim.experiments.active is None
        sim.experiments.start(job["id"])
        await sim.experiments.monitor
        assert job["status"] == "complete"
        assert sim.world.snapshot() == before
        await sim.experiments.close()
    asyncio.run(run())


def test_scientist_api_approval_and_report():
    with TestClient(app, headers={"host": "127.0.0.1:8000"}) as client:
        assert client.get("/api/scientist").status_code == 200
        assert client.get("/api/scientist/lineage?identifier=1").json()["records"][0]["id"] == 1
        job = client.post("/api/experiments", json={"ticks": 10, "seeds": [1]}).json()
        assert job["status"] == "awaiting_approval"
        assert client.post(f"/api/experiments/{job['id']}/start", json={"approved": False}).status_code == 422
        assert client.get(f"/api/experiments/{job['id']}/report").status_code == 409
        assert client.post(f"/api/experiments/{job['id']}/cancel").json()["status"] == "cancelled"
