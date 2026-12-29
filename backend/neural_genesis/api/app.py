import asyncio
import logging
import sqlite3
import time
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, model_validator

from neural_genesis.simulation.world import Config, DT, World
from neural_genesis.intelligence.cortex import Cortex, CortexConfig, ProviderError
from neural_genesis.scientist.observer import Observer
from neural_genesis.scientist.experiments import Experiments, ExperimentSpec, report, markdown_report, suggestions
from neural_genesis.scientist.storage import ResearchStore, session_id

LOCAL_HOSTS = {f"{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (8000, 5173, 4173)}
LOCAL_ORIGINS = {"http://" + host for host in LOCAL_HOSTS}
logger = logging.getLogger(__name__)


class WorldConfig(BaseModel):
    width: float = Field(1400, ge=200, le=3000)
    height: float = Field(700, ge=200, le=3000)
    initial_population: int = Field(100, ge=0, le=500)
    max_population: int = Field(300, ge=1, le=500)
    max_resources: int = Field(180, ge=0, le=400)
    mutation_rate: float = Field(0.08, ge=0, le=1)
    seed: int = Field(42, ge=0, le=2**32 - 1)
    provider: Literal["native", "mock"] = "native"

    @model_validator(mode="after")
    def check_population(self):
        if self.initial_population > self.max_population:
            raise ValueError("initial_population must not exceed max_population")
        return self


class Speed(BaseModel):
    speed: float = Field(ge=0.25, le=4)


class Approval(BaseModel):
    approved: Literal[True]


class Simulation:
    """Single event-loop owner. Slow subscribers only retain the newest snapshot."""

    def __init__(self, store=None):
        self.world = World()
        self.running = False
        self.speed = 1.0
        self.clients = set()
        self.cortex = Cortex()
        self.observer = Observer(self.world)
        self.experiments = Experiments()
        self.interpretations = []
        self.store = store
        self.session = session_id()
        self.saved_lineage = {}
        self.saved_discoveries = set()
        self.saved_jobs = {}
        self.last_persist = 0

    def persist(self, mark_only=False):
        if not self.store:
            return
        import json
        lineage = []
        saved_lineage = dict(self.saved_lineage)
        saved_discoveries = set(self.saved_discoveries)
        saved_jobs = dict(self.saved_jobs)
        for identifier, record in self.observer.lineage.items():
            signature = record["death_tick"]
            if identifier not in self.saved_lineage or self.saved_lineage[identifier] != signature:
                lineage.append((f"{self.session}:{identifier}", {"session": self.session, **record}))
                saved_lineage[identifier] = signature
        discoveries = []
        for record in self.observer.discoveries:
            key = f'{self.session}:{record["tick"]}:{record["kind"]}'
            if key not in self.saved_discoveries:
                discoveries.append((key, {"session": self.session, **record}))
                saved_discoveries.add(key)
        if not mark_only:
            if lineage:
                self.store.put("lineage", lineage)
            if discoveries:
                self.store.put("discoveries", discoveries)
        # Keep tracking bounded even when the world runs for a long time.
        saved_lineage = {i: v for i, v in saved_lineage.items() if i in self.observer.lineage}
        if len(saved_discoveries) > 4000:
            saved_discoveries = {f'{self.session}:{r["tick"]}:{r["kind"]}' for r in self.observer.discoveries}
        for job in self.experiments.jobs.values():
            signature = json.dumps(job, sort_keys=True)
            if self.saved_jobs.get(job["id"]) != signature:
                if not mark_only:
                    self.store.put("experiments", [(job["id"], job)])
                    if job["status"] == "complete":
                        self.store.put("reports", [(job["id"], report(job))])
                saved_jobs[job["id"]] = signature
        self.saved_lineage = saved_lineage
        self.saved_discoveries = saved_discoveries
        self.saved_jobs = {i: s for i, s in saved_jobs.items() if i in self.experiments.jobs}

    def replace(self, config):
        self.persist()
        self.cortex.invalidate()
        self.world = World(config)
        self.observer = Observer(self.world)
        self.interpretations.clear()
        self.session = session_id()
        self.saved_lineage.clear()
        self.saved_discoveries.clear()

    def advance(self):
        self.world.step()
        self.observer.observe(self.world)
        self.cortex.schedule(self.world)

    def publish(self):
        if self.clients:
            snapshot = self.state()
            for queue in self.clients:
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait(snapshot)

    def state(self):
        return {**self.world.snapshot(), "running": self.running, "speed": self.speed}

    async def run(self):
        while True:
            await asyncio.sleep(DT / self.speed)
            if self.running:
                self.advance()
                self.publish()
            if time.monotonic() - self.last_persist >= 2:
                try:
                    self.persist()
                except (sqlite3.Error, OSError, ValueError):
                    logger.exception("Research persistence failed; will retry")
                self.last_persist = time.monotonic()


@asynccontextmanager
async def lifespan(app):
    app.state.sim = Simulation(ResearchStore())
    task = asyncio.create_task(app.state.sim.run())
    yield
    task.cancel()
    app.state.sim.cortex.invalidate()
    await app.state.sim.experiments.close()
    app.state.sim.persist()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Neural Genesis", lifespan=lifespan)


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("host") not in LOCAL_HOSTS:
        return JSONResponse({"detail": "Untrusted host"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and origin not in LOCAL_ORIGINS:
        return JSONResponse({"detail": "Untrusted origin"}, status_code=403)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def safe_validation(request, exc):
    # Validation errors can contain raw input, including API keys.
    return JSONResponse({"detail": [{"loc": list(e["loc"]), "type": e["type"]} for e in exc.errors()]},
                        status_code=422)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.1.0-alpha.1"}


@app.get("/api/world")
async def world():
    return app.state.sim.state()


@app.get("/api/config")
async def config():
    return asdict(app.state.sim.world.config)


@app.put("/api/config")
async def configure(config: WorldConfig):
    sim = app.state.sim
    sim.running = False
    sim.replace(Config(**config.model_dump()))
    sim.publish()
    return sim.state()


@app.post("/api/start")
async def start():
    sim = app.state.sim
    sim.running = True
    sim.publish()
    return {"running": True}


@app.post("/api/pause")
async def pause():
    sim = app.state.sim
    sim.running = False
    sim.publish()
    return {"running": False}


@app.post("/api/reset")
async def reset():
    sim = app.state.sim
    sim.running = False
    sim.replace(sim.world.config)
    sim.publish()
    return sim.state()


@app.post("/api/step")
async def step():
    sim = app.state.sim
    if sim.running:
        raise HTTPException(409, "Pause before stepping")
    sim.advance()
    sim.publish()
    return sim.state()


@app.post("/api/speed")
async def speed(value: Speed):
    sim = app.state.sim
    sim.speed = value.speed
    sim.publish()
    return {"speed": sim.speed}


@app.get("/api/stats")
async def stats():
    return app.state.sim.world.stats()


@app.get("/api/cortex")
async def cortex_state():
    return app.state.sim.cortex.public()


@app.put("/api/cortex")
async def cortex_configure(config: CortexConfig):
    if config.mode != "native" and not config.model:
        raise HTTPException(422, "A model identifier is required")
    sim = app.state.sim
    sim.cortex.configure(config)
    sim.world.strategy = None
    sim.publish()
    return sim.cortex.public()


@app.post("/api/cortex/models")
async def cortex_models(config: CortexConfig):
    if config.mode != "local" or config.provider != "ollama":
        raise HTTPException(422, "Model discovery requires Ollama")
    try:
        models = await app.state.sim.cortex.invoke(config, discover=True)
        return {"models": models}
    except ProviderError as exc:
        raise HTTPException(503, exc.reason) from None


@app.post("/api/cortex/test")
async def cortex_test(config: CortexConfig):
    if config.mode == "native":
        return {"status": "native", "latency_ms": 0}
    if not config.model:
        raise HTTPException(422, "A model identifier is required")
    cortex = app.state.sim.cortex
    start = time.monotonic()
    try:
        await cortex.invoke(config, {"population": 0, "resources": 0})
        return {"status": "mock" if config.provider == "mock" else "connected",
                "latency_ms": round((time.monotonic() - start) * 1000, 1)}
    except ProviderError as exc:
        raise HTTPException(503, exc.reason) from None


@app.post("/api/cortex/cancel")
async def cortex_cancel():
    sim = app.state.sim
    sim.cortex.cancel(sim.world)
    return sim.cortex.public()


@app.get("/api/scientist")
async def scientist():
    sim = app.state.sim
    return sim.observer.analyze(sim.cortex.events)


@app.get("/api/scientist/lineage")
async def lineage(identifier: int | None = None):
    return {"records": app.state.sim.observer.tree(identifier), "capacity": 3000}


@app.get("/api/scientist/suggestions")
async def scientist_suggestions():
    sim = app.state.sim
    return suggestions(sim.world, sim.observer)


@app.get("/api/research/storage")
async def research_storage():
    app.state.sim.persist()
    return app.state.sim.store.export()


@app.delete("/api/research/storage")
async def delete_research(approval: Approval):
    sim = app.state.sim
    sim.store.clear()
    sim.persist(mark_only=True)
    return {"deleted": True, "note": "New observations will continue to be stored."}


@app.get("/api/experiments")
async def experiments():
    return list(app.state.sim.experiments.jobs.values())


@app.post("/api/experiments")
async def propose_experiment(spec: ExperimentSpec):
    try:
        return app.state.sim.experiments.propose(spec)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


def get_job(identifier):
    job = app.state.sim.experiments.jobs.get(identifier)
    if job is None:
        raise HTTPException(404, "Experiment not found")
    return job


@app.post("/api/experiments/{identifier}/start")
async def start_experiment(identifier: str, approval: Approval):
    get_job(identifier)
    try:
        return app.state.sim.experiments.start(identifier)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@app.post("/api/experiments/{identifier}/cancel")
async def cancel_experiment(identifier: str):
    get_job(identifier)
    return app.state.sim.experiments.cancel(identifier)


@app.get("/api/experiments/{identifier}/report")
async def experiment_report(identifier: str, format: Literal["json", "markdown"] = "json"):
    try:
        data = report(get_job(identifier))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    if format == "markdown":
        return Response(markdown_report(data), media_type="text/markdown",
                        headers={"Content-Disposition": f'attachment; filename="experiment-{identifier}.md"'})
    return data


@app.post("/api/experiments/{identifier}/interpret")
async def interpret_experiment(identifier: str):
    sim = app.state.sim
    job = get_job(identifier)
    if job["status"] != "complete" or sim.cortex.config.mode == "native":
        raise HTTPException(409, "A completed experiment and configured Cortex provider are required")
    config = sim.cortex.config
    try:
        result = await sim.cortex.invoke(config, {"paired_differences": job["comparison"]}, interpret=True)
    except ProviderError as exc:
        raise HTTPException(503, exc.reason) from None
    if sim.experiments.jobs.get(identifier) is not job:
        raise HTTPException(409, "Experiment no longer available")
    job["interpretation"] = {"source": "mock" if config.provider == "mock" else "AI",
                             "text": result.interpretation}
    return job["interpretation"]


@app.get("/api/organisms/{identifier}")
async def organism(identifier: int):
    sim = app.state.sim
    result = sim.world.inspect(identifier)
    if result is None:
        raise HTTPException(404, "Organism not found")
    record = sim.observer.lineage.get(identifier)
    result["birth_tick"] = record["birth_tick"] if record else None
    result["offspring"] = [r["id"] for r in sim.observer.lineage.values() if r["parent"] == identifier][:100]
    return result


@app.websocket("/ws")
async def stream(ws: WebSocket):
    if (ws.headers.get("host") not in LOCAL_HOSTS or
            (ws.headers.get("origin") and ws.headers["origin"] not in LOCAL_ORIGINS)):
        await ws.close(code=1008)
        return
    sim = app.state.sim
    if len(sim.clients) >= 16:
        await ws.close(code=1013)
        return
    await ws.accept()
    queue = asyncio.Queue(maxsize=1)
    sim.clients.add(queue)
    queue.put_nowait(sim.state())

    async def send():
        while True:
            await ws.send_json(await queue.get())

    async def receive():
        while True:
            await ws.receive_text()

    tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        sim.clients.discard(queue)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
