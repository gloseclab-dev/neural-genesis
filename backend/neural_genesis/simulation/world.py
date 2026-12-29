from dataclasses import asdict, dataclass

import numpy as np

from neural_genesis.genetics.genome import Genome
from neural_genesis.intelligence.providers import make_provider

DT = 0.1
MAX_ENERGY = 120.0
RESOURCE_ENERGY = 28.0


@dataclass
class Config:
    width: float = 1400
    height: float = 700
    initial_population: int = 100
    max_population: int = 300
    max_resources: int = 180
    mutation_rate: float = 0.08
    seed: int = 42
    provider: str = "native"


@dataclass
class Organism:
    id: int
    parent: int | None
    generation: int
    position: np.ndarray
    energy: float
    genome: Genome
    age: float = 0
    heading: float = 0


class World:
    def __init__(self, config=None):
        self.config = config or Config()
        self.rng = np.random.default_rng(self.config.seed)
        self.provider = make_provider(self.config.provider)
        self.tick = 0
        self.next_id = 1
        self.births = self.deaths = 0
        self.consumed_resources = 0
        self.cohorts = {}
        self.strategy = None
        self.decisions = {}
        self.organisms = []
        self.resources = []
        self.extent = np.array([self.config.width, self.config.height])
        for _ in range(self.config.initial_population):
            self.organisms.append(self.new_organism(Genome.random(self.rng)))
        for _ in range(self.config.max_resources):
            self.resources.append(self.rng.random(2) * self.extent)

    def new_organism(self, genome, parent=None):
        organism = Organism(self.next_id, parent.id if parent else None,
                            parent.generation + 1 if parent else 0,
                            parent.position.copy() if parent else self.rng.random(2) * self.extent,
                            22.0 if parent else float(self.rng.uniform(35, 65)), genome)
        self.next_id += 1
        return organism

    def step(self):
        self.tick += 1
        orgs = self.organisms
        if orgs:
            for o in orgs:
                cohort = self.cohorts.setdefault(min(o.generation, 63), {"seconds": 0.0, "harvest": 0.0, "births": 0})
                cohort["seconds"] += DT
            pos = np.array([o.position for o in orgs])
            traits = np.array([o.genome.traits for o in orgs])
            delta = np.zeros((len(orgs), 2))
            distance = np.ones(len(orgs))
            if self.resources:
                offsets = np.array(self.resources)[None, :, :] - pos[:, None, :]
                dist2 = np.sum(offsets ** 2, axis=2)
                nearest = np.argmin(dist2, axis=1)
                d = np.sqrt(dist2[np.arange(len(orgs)), nearest])
                visible = d <= traits[:, 1]
                delta[visible] = offsets[np.arange(len(orgs)), nearest][visible] / np.maximum(d[visible, None], 1e-9)
                distance[visible] = d[visible] / traits[visible, 1]
            pair2 = np.sum((pos[:, None, :] - pos[None, :, :]) ** 2, axis=2)
            density = ((pair2 < 35 ** 2).sum(axis=1) - 1) / max(1, self.config.max_population - 1)
            inputs = np.column_stack(([o.energy / MAX_ENERGY for o in orgs], delta, distance, density))
            outputs = self.provider.decide(inputs, np.array([o.genome.weights for o in orgs]))
            native_outputs = outputs.copy()
            if self.strategy is not None:
                s = self.strategy
                outputs[:, :2] += delta * s.resource_seeking
                outputs[:, :2] = np.clip(outputs[:, :2], -1, 1)
                outputs[:, 2] = np.clip(outputs[:, 2] + s.exploration, 0, 1)
                outputs[:, 3] = np.clip(outputs[:, 3] + s.resting, 0, 1)
            self.decisions = {o.id: (inputs[i].tolist(), native_outputs[i].tolist(), outputs[i].tolist())
                              for i, o in enumerate(orgs)}
            for i, o in enumerate(orgs):
                direction = outputs[i, :2]
                direction = direction / max(1.0, float(np.linalg.norm(direction)))
                if np.linalg.norm(direction) > 1e-6:
                    o.heading = float(np.arctan2(direction[1], direction[0]))
                intensity, rest = outputs[i, 2:]
                movement = traits[i, 0] * 12 * intensity * (1 - rest) * DT
                o.position = np.clip(o.position + direction * movement, 0, self.extent)
                cost = DT * (traits[i, 3] / traits[i, 2] + movement / DT * 0.045 / traits[i, 2])
                o.energy = max(0.0, o.energy - cost)
                o.age += DT
            # Consume each resource at most once, in stable organism order.
            if self.resources:
                moved = np.array([o.position for o in orgs])
                distances = np.sum((moved[:, None, :] - np.array(self.resources)[None, :, :]) ** 2, axis=2)
                distances[[o.energy <= 0 for o in orgs], :] = np.inf
                nearest = np.argmin(distances, axis=0)
                consumed = distances[nearest, np.arange(len(self.resources))] <= 8 ** 2
                for j in np.flatnonzero(consumed):
                    self.consumed_resources += 1
                    o = orgs[int(nearest[j])]
                    gained = min(RESOURCE_ENERGY, MAX_ENERGY - o.energy)
                    o.energy = min(MAX_ENERGY, o.energy + RESOURCE_ENERGY)
                    self.cohorts[min(o.generation, 63)]["harvest"] += gained
                self.resources = [r for j, r in enumerate(self.resources) if not consumed[j]]
            alive = [o for o in orgs if o.energy > 0]
            self.deaths += len(orgs) - len(alive)
            children = []
            for o in alive:
                if len(alive) + len(children) >= self.config.max_population:
                    break
                if o.energy >= o.genome.traits[4]:
                    o.energy -= 22
                    self.cohorts[min(o.generation, 63)]["births"] += 1
                    child = self.new_organism(o.genome.child(self.rng, self.config.mutation_rate), o)
                    child.position = np.clip(child.position + self.rng.normal(0, 3, 2), 0, self.extent)
                    children.append(child)
            self.births += len(children)
            self.organisms = alive + children
            self.decisions = {o.id: self.decisions[o.id] for o in alive if o.id in self.decisions}
        # Seeded fractional regeneration, bounded by capacity.
        if len(self.resources) < self.config.max_resources and self.rng.random() < 0.65:
            self.resources.append(self.rng.random(2) * self.extent)

    def stats(self):
        orgs = self.organisms
        return {"population": len(orgs), "resources": len(self.resources), "births": self.births,
                "deaths": self.deaths, "max_generation": max((o.generation for o in orgs), default=0),
                "mean_energy": float(np.mean([o.energy for o in orgs])) if orgs else 0,
                "mean_generation": float(np.mean([o.generation for o in orgs])) if orgs else 0,
                "cohorts": [{"generation": g, "organism_seconds": c["seconds"],
                             "energy_per_second": c["harvest"] / c["seconds"],
                             "births_per_second": c["births"] / c["seconds"]}
                            for g, c in sorted(self.cohorts.items())]}

    def snapshot(self):
        return {"tick": self.tick, "time": round(self.tick * DT, 2), "config": asdict(self.config),
                "stats": self.stats(), "resources": [p.tolist() for p in self.resources],
                "organisms": [{"id": o.id, "x": float(o.position[0]), "y": float(o.position[1]),
                               "energy": o.energy, "generation": o.generation, "heading": o.heading,
                               "visual": [*o.genome.traits.tolist(), *o.genome.weights[:4].tolist()]}
                              for o in self.organisms]}

    def inspect(self, identifier):
        for o in self.organisms:
            if o.id == identifier:
                neural = None
                if identifier in self.decisions and self.config.provider == "native":
                    from neural_genesis.genetics.genome import INPUTS, HIDDEN
                    inputs, outputs, applied = self.decisions[identifier]
                    w = o.genome.weights
                    a = INPUTS * HIDDEN
                    hidden = np.tanh(np.asarray(inputs) @ w[:a].reshape(INPUTS, HIDDEN) + w[a:a+HIDDEN])
                    neural = {"inputs": inputs, "hidden": hidden.tolist(), "outputs": outputs,
                              "applied_outputs": applied}
                return {"id": o.id, "parent": o.parent, "generation": o.generation, "neural": neural,
                        "age": o.age, "energy": o.energy, "genome": o.genome.describe(),
                        "weights": o.genome.weights.tolist()}
        return None
