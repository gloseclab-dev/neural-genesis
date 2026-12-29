"""Bounded paired experiments in a separate process. No user code is accepted."""
import asyncio
import multiprocessing as mp
import queue
import time
from collections import deque
from uuid import uuid4

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from neural_genesis.intelligence.cortex import Proposal
from neural_genesis.scientist.observer import stamp
from neural_genesis.simulation.world import Config, World


class ExperimentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    population: int = Field(default=60, ge=1, le=150)
    resources: int = Field(default=100, ge=0, le=250)
    mutation_rate: float = Field(default=0.08, ge=0, le=1)
    intelligence: str = Field(default="native", pattern="^(native|mock)$")

    def world(self, seed):
        return Config(initial_population=self.population, max_population=200, max_resources=self.resources,
                      mutation_rate=self.mutation_rate, seed=seed)


class ExperimentSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(default="Compare mutation rates", min_length=1, max_length=300)
    hypothesis: str = Field(default="Mutation rate may affect diversity.", min_length=1, max_length=500)
    seeds: list[int] = Field(default_factory=lambda: [42, 43, 44], min_length=1, max_length=3)
    ticks: int = Field(default=100, ge=10, le=1000)
    baseline: ExperimentConfig = Field(default_factory=ExperimentConfig)
    experimental: ExperimentConfig = Field(default_factory=ExperimentConfig)

    @model_validator(mode="after")
    def seeds_valid(self):
        if len(set(self.seeds)) != len(self.seeds) or any(s < 0 or s > 2**32 - 1 for s in self.seeds):
            raise ValueError("Seeds must be unique unsigned 32-bit integers")
        return self


def suggestions(world, observer):
    base = ExperimentConfig(population=max(1, min(150, world.config.initial_population)),
                            resources=min(250, world.config.max_resources),
                            mutation_rate=world.config.mutation_rate)
    seeds = [(world.config.seed + i) % (2**32) for i in range(3)]
    evidence = {"tick": world.tick, "samples": len(observer.samples)}
    if observer.samples:
        evidence["population"] = observer.samples[-1]["population"]
    arms = [
        ("Mutation rate comparison", "Changing mutation rate may alter genome diversity.",
         base.model_copy(update={"mutation_rate": min(1, base.mutation_rate + 0.1)
                                if base.mutation_rate < 1 else 0.9})),
        ("Resource availability comparison", "Changing resource capacity may alter population trajectories.",
         base.model_copy(update={"resources": max(0, base.resources // 2) if base.resources else 50}))]
    return [{"evidence": evidence, "spec": ExperimentSpec(objective=title, hypothesis=hypothesis,
             seeds=seeds, baseline=base, experimental=arm).model_dump()}
            for title, hypothesis, arm in arms]


def summarize(world):
    stats = world.stats()
    seconds = sum(c["seconds"] for c in world.cohorts.values())
    harvest = sum(c["harvest"] for c in world.cohorts.values())
    from neural_genesis.scientist.observer import diversity
    return {"tick": world.tick, "population": stats["population"], "resources": stats["resources"],
            "births": stats["births"], "deaths": stats["deaths"], "mean_energy": stats["mean_energy"],
            "max_generation": stats["max_generation"], "harvest_per_second": harvest / seconds if seconds else None,
            "diversity": diversity(world.organisms)["mean_distance"]}


def run_worker(spec, output, cancelled):
    try:
        total = len(spec["seeds"]) * 2 * spec["ticks"]
        done, results = 0, []
        for seed in spec["seeds"]:
            for arm in ("baseline", "experimental"):
                config = ExperimentConfig(**spec[arm])
                world = World(config.world(seed))
                if config.intelligence == "mock":
                    world.strategy = Proposal(exploration=0.05, resource_seeking=0.0, resting=0.0)
                samples = [summarize(world)]
                for tick in range(1, spec["ticks"] + 1):
                    if cancelled.is_set():
                        output.put(("cancelled", done / total))
                        return
                    world.step()
                    done += 1
                    if tick % 50 == 0 or tick == spec["ticks"]:
                        samples.append(summarize(world))
                        output.put(("progress", done / total))
                results.append({"seed": seed, "arm": arm, "measurements": samples})
        output.put(("complete", results))
    except Exception:
        output.put(("failed", "Experiment worker failed"))


def compare(results):
    by_seed = {}
    for run in results:
        by_seed.setdefault(run["seed"], {})[run["arm"]] = run["measurements"][-1]
    metrics = {}
    for key in ("population", "births", "deaths", "mean_energy", "max_generation", "harvest_per_second", "diversity"):
        differences = [arms["experimental"][key] - arms["baseline"][key] for arms in by_seed.values()
                       if arms["experimental"][key] is not None and arms["baseline"][key] is not None]
        n = len(differences)
        metrics[key] = {"pairs": n, "mean_difference": float(np.mean(differences)) if n else None,
                        "standard_error": float(np.std(differences, ddof=1) / np.sqrt(n)) if n > 1 else None}
    return metrics


class Experiments:
    def __init__(self):
        self.jobs = {}
        self.active = None
        self.process = self.signal = self.monitor = None

    def propose(self, spec):
        if len(self.jobs) >= 12:
            victim = next((k for k, v in self.jobs.items() if v["status"] in
                           ("complete", "cancelled", "failed", "awaiting_approval")), None)
            if victim is None:
                raise ValueError("Experiment storage full")
            del self.jobs[victim]
        identifier = uuid4().hex
        job = {"id": identifier, "created": stamp(), "status": "awaiting_approval",
               "progress": 0, "spec": spec.model_dump(), "results": [], "comparison": None}
        self.jobs[identifier] = job
        return job

    def start(self, identifier):
        job = self.jobs[identifier]
        if self.active or job["status"] != "awaiting_approval":
            raise ValueError("Only one approved experiment may run at a time")
        ctx = mp.get_context("spawn")
        output, signal = ctx.Queue(maxsize=64), ctx.Event()
        process = ctx.Process(target=run_worker, args=(job["spec"], output, signal), daemon=True)
        process.start()
        self.active, self.process, self.signal = identifier, process, signal
        job["status"] = "running"
        self.monitor = asyncio.create_task(self.watch(job, process, output))
        return job

    async def watch(self, job, process, output):
        start = time.monotonic()
        try:
            while True:
                try:
                    kind, value = output.get_nowait()
                    if kind == "progress":
                        job["progress"] = value
                    elif kind == "complete":
                        job.update(status="complete", progress=1, results=value, comparison=compare(value))
                        break
                    else:
                        job["status"] = kind
                        break
                except queue.Empty:
                    if not process.is_alive():
                        job["status"] = "cancelled" if self.signal.is_set() else "failed"
                        break
                if time.monotonic() - start > 300:
                    self.signal.set()
                    job["status"] = "failed"
                    break
                await asyncio.sleep(0.05)
        finally:
            if process.is_alive():
                self.signal.set()
            await asyncio.to_thread(process.join, 2)
            if process.is_alive():
                process.terminate()
                await asyncio.to_thread(process.join, 2)
            output.close()
            self.active = self.process = self.signal = self.monitor = None

    def cancel(self, identifier):
        job = self.jobs[identifier]
        if job["status"] == "awaiting_approval":
            job["status"] = "cancelled"
        elif self.active == identifier:
            self.signal.set()
        return job

    async def close(self):
        if self.signal:
            self.signal.set()
        if self.monitor:
            await self.monitor


def report(job):
    if job["status"] != "complete":
        raise ValueError("Report requires a completed experiment")
    result = {"title": "NEURAL GENESIS experiment " + job["id"], "created": job["created"],
            "objective": job["spec"]["objective"], "hypothesis": job["spec"]["hypothesis"],
            "configuration": job["spec"], "methodology": "Paired seeded simulations, equal tick duration. "
            "Differences are experimental minus baseline at the final tick.",
            "observations": job["results"], "measured_results": job["comparison"],
            "limitations": "Simulated data. At most three paired seeds. Standard error is undefined for one pair. "
            "Differences do not establish general causation. Mock intelligence is deterministic and synthetic.",
            "follow_up": "Repeat with more seeds and vary one parameter at a time."}
    if job.get("interpretation"):
        result["ai_interpretation"] = job["interpretation"]
    return result


def markdown_report(data):
    import json
    lines = ["# " + data["title"]]
    for key in ("objective", "hypothesis", "configuration", "methodology", "observations",
                "measured_results", "limitations", "follow_up", "ai_interpretation"):
        if key not in data:
            continue
        value = data[key]
        lines.extend(["", "## " + key.replace("_", " ").title(),
                      value if isinstance(value, str) else "```json\n" + json.dumps(value, indent=2) + "\n```"])
    return "\n".join(lines)
