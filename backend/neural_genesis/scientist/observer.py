from collections import OrderedDict, deque
from datetime import datetime, timezone

import numpy as np

from neural_genesis.genetics.genome import BOUNDS
from neural_genesis.simulation.world import DT

TRAIT_NAMES = ("speed", "sensory_range", "efficiency", "metabolism", "reproduction_threshold")


def stamp():
    return datetime.now(timezone.utc).isoformat()


def distribution(values):
    if not len(values):
        return {"count": 0, "min": None, "mean": None, "max": None, "std": None}
    a = np.asarray(values, dtype=float)
    return {"count": len(a), "min": float(a.min()), "mean": float(a.mean()),
            "max": float(a.max()), "std": float(a.std())}


def diversity(organisms):
    # Deterministic, evenly spaced sample bounds pairwise work.
    if not organisms:
        return {"sample_size": 0, "mean_distance": None, "clusters": []}
    indices = np.linspace(0, len(organisms) - 1, min(100, len(organisms)), dtype=int)
    sample = [organisms[i] for i in indices]
    traits = np.array([o.genome.traits for o in sample])
    normalized = (traits - BOUNDS[:, 0]) / (BOUNDS[:, 1] - BOUNDS[:, 0])
    weights = np.array([o.genome.weights for o in sample]) / 4
    vectors = np.column_stack((normalized / np.sqrt(5), weights / np.sqrt(weights.shape[1])))
    distance = np.sqrt(np.sum((vectors[:, None] - vectors[None, :]) ** 2, axis=2))
    mean = float(distance[np.triu_indices(len(sample), 1)].mean()) if len(sample) > 1 else None
    centers, members = [], []
    for vector, organism in zip(vectors, sample):
        d = [np.linalg.norm(vector - c) for c in centers]
        if not d or (min(d) > 0.20 and len(centers) < 12):
            centers.append(vector.copy())
            members.append([organism.id])
        else:
            i = int(np.argmin(d))
            members[i].append(organism.id)
            centers[i] += (vector - centers[i]) / len(members[i])
    return {"sample_size": len(sample), "mean_distance": mean,
            "clusters": [{"size": len(m), "representative": m[0]} for m in members]}


class Observer:
    """Copies bounded measurements and lineage records. Never changes a World."""
    def __init__(self, world):
        self.samples = deque(maxlen=600)
        self.lineage = OrderedDict()
        self.live = set()
        self.last_sample = -1
        self.discoveries = deque(maxlen=200)
        self.analyzed_tick = -1
        self.observe(world, force=True)

    def observe(self, world, force=False):
        current = {o.id for o in world.organisms}
        for o in world.organisms:
            if o.id in self.lineage:
                continue
            parent = self.lineage.get(o.parent)
            traits = o.genome.describe()
            diff = None if not parent else {k: traits[k] - parent["genome"][k] for k in traits
                                            if traits[k] != parent["genome"][k]}
            self.lineage[o.id] = {"id": o.id, "parent": o.parent, "generation": o.generation,
                "birth_tick": world.tick, "death_tick": None, "genome": traits,
                "mutation_differences": diff, "weight_mutations": None}
            # Compare inherited weights while the parent is still available.
            if o.parent is not None:
                p = next((p for p in world.organisms if p.id == o.parent), None)
                if p is not None:
                    self.lineage[o.id]["weight_mutations"] = int(np.count_nonzero(o.genome.weights != p.genome.weights))
        for identifier in self.live - current:
            if identifier in self.lineage:
                self.lineage[identifier]["death_tick"] = world.tick
        self.live = current
        while len(self.lineage) > 3000:
            # Prefer evicting dead records so live organisms retain birth information.
            victim = next((i for i in self.lineage if i not in current), None)
            if victim is None:
                break
            del self.lineage[victim]
        if not force and world.tick - self.last_sample < 10:
            return
        self.last_sample = world.tick
        stats = world.stats()
        traits = [o.genome.traits for o in world.organisms]
        self.samples.append({"tick": world.tick, "timestamp": stamp(), "population": len(current),
            "resources": len(world.resources), "births": world.births, "deaths": world.deaths,
            "consumed_resources": world.consumed_resources,
            "harvest": sum(c["harvest"] for c in world.cohorts.values()),
            "organism_seconds": sum(c["seconds"] for c in world.cohorts.values()),
            "energy": distribution([o.energy for o in world.organisms]),
            "generation": stats["max_generation"], "mean_generation": stats["mean_generation"],
            "mean_traits": dict(zip(TRAIT_NAMES, map(float, np.mean(traits, axis=0)))) if traits else {},
            "diversity": diversity(world.organisms), "cohorts": stats["cohorts"]})
        self.analyze()

    def tree(self, identifier=None, depth=3):
        records = self.lineage
        if identifier is None:
            return list(records.values())[-40:]
        if identifier not in records:
            return []
        found = {identifier}
        p = records[identifier]["parent"]
        for _ in range(depth):
            if p not in records or p in found:
                break
            found.add(p)
            p = records[p]["parent"]
        frontier = {identifier}
        for _ in range(depth):
            children = [i for i, r in records.items() if r["parent"] in frontier and i not in found]
            frontier = set(children[:max(0, 200 - len(found))])
            found.update(frontier)
            if len(found) >= 200:
                break
        return [r for i, r in records.items() if i in found]

    def analyze(self, cortex_events=()):
        samples = list(self.samples)
        if not samples:
            return {"samples": [], "discoveries": [], "cortex_events": list(cortex_events)}
        if samples[-1]["tick"] == self.analyzed_tick:
            return {"samples": samples, "discoveries": list(self.discoveries),
                    "cortex_events": list(cortex_events)[-100:]}
        window = samples[-12:]
        first, last = window[0], window[-1]
        discoveries = []
        def add(kind, title, measurements, limitation):
            discoveries.append({"kind": kind, "classification": "observation", "title": title,
                "timestamp": last["timestamp"], "tick": last["tick"], "window": [first["tick"], last["tick"]],
                "sample_size": len(window), "measurements": measurements, "limitations": limitation})
        if len(window) > 1:
            for key, label in (("population", "Population"), ("resources", "Resource availability")):
                change = last[key] - first[key]
                if change:
                    add(key, label + (" increased" if change > 0 else " decreased"),
                        {"start": first[key], "end": last[key], "change": change}, "Endpoint comparison within one world.")
            for key, label in (("births", "Births"), ("deaths", "Deaths")):
                delta = last[key] - first[key]
                seconds = (last["tick"] - first["tick"]) * DT
                if delta and seconds > 0:
                    add(key, label + " observed", {"count": delta, "per_second": delta / seconds},
                        "Rates depend on population size and window length.")
            a, b = first["diversity"]["mean_distance"], last["diversity"]["mean_distance"]
            if a is not None and b is not None and abs(b - a) > 0.01:
                add("diversity", "Genome diversity changed", {"start": a, "end": b},
                    "Distance uses normalized traits and weights from at most 100 organisms.")
            def efficiency(s):
                return s["harvest"] / s["organism_seconds"] if s["organism_seconds"] else None
            a, b = efficiency(first), efficiency(last)
            if a is not None and b is not None and abs(b - a) > 0.01:
                add("harvest", "Lifetime energy harvest rate changed", {"start": a, "end": b},
                    "Harvest per organism-second is a proxy for resource acquisition, not metabolic efficiency.")
            if last["generation"] > first["generation"]:
                add("generation", "Generation progression observed",
                    {"start": first["generation"], "end": last["generation"]}, "Maximum living generation can decrease.")
            if len(window) >= 3:
                mid = window[len(window) // 2]
                def rate(a, b, key):
                    seconds = (b["tick"] - a["tick"]) * DT
                    return (b[key] - a[key]) / seconds if seconds > 0 else None
                early, late = rate(first, mid, "births"), rate(mid, last, "births")
                if early is not None and late is not None and early != late:
                    add("reproduction", "Reproductive rate changed", {"early": early, "late": late},
                        "Births per world-second depend on population size.")
                a, b = first["mean_traits"].get("efficiency"), last["mean_traits"].get("efficiency")
                if a is not None and b is not None and abs(b - a) > 0.01:
                    add("efficiency", "Mean inherited efficiency changed", {"start": a, "end": b},
                        "Inherited trait values describe living organisms and may reflect selection or drift.")
            cohorts = [c for c in last["cohorts"] if c["organism_seconds"] > 0]
            if len(cohorts) >= 2 and (cohorts[0]["energy_per_second"] != cohorts[-1]["energy_per_second"]
                                      or cohorts[0]["births_per_second"] != cohorts[-1]["births_per_second"]):
                add("cohorts", "Generation measurements differ", {"first": cohorts[0], "last": cohorts[-1]},
                    "Cohort rates have unequal exposure and do not establish causation.")
            old_clusters = {c["representative"] for c in first["diversity"]["clusters"] if c["size"] >= 3}
            emerging = [c for c in last["diversity"]["clusters"]
                        if c["size"] >= 3 and c["representative"] not in old_clusters]
            if emerging:
                add("cluster_change", "Newly represented genome clusters", {"clusters": emerging},
                    "Greedy cluster representatives can change with sampling. These are descriptive groups.")
        if last["population"] == 0:
            if any(s["population"] > 0 for s in samples):
                add("extinction", "Population extinct", {"population": 0}, "No organisms remain in this world.")
            else:
                add("empty", "World has no organisms", {"population": 0}, "No prior living population was observed.")
        clusters = [c for c in last["diversity"]["clusters"] if c["size"] >= 3]
        if clusters:
            add("clusters", "Genome clusters observed", {"clusters": clusters},
                "Greedy clusters are descriptive and depend on sampling and threshold.")
        self.discoveries.extend(discoveries)
        self.analyzed_tick = last["tick"]
        return {"samples": samples, "discoveries": list(self.discoveries), "cortex_events": list(cortex_events)[-100:]}
