import numpy as np
import pytest

from neural_genesis.genetics.genome import BOUNDS, Genome
from neural_genesis.simulation.world import Config, DT, World
from neural_genesis.intelligence.providers import NativeProvider


def test_seeded_reproducibility():
    a, b = World(Config(seed=123)), World(Config(seed=123))
    for _ in range(12):
        a.step()
        b.step()
    assert a.snapshot() == b.snapshot()
    assert World(Config(seed=124)).snapshot() != World(Config(seed=123)).snapshot()


def test_mutation_bounds_and_inheritance():
    rng = np.random.default_rng(4)
    parent = Genome.random(rng)
    child = parent.child(rng, 0)
    assert np.array_equal(parent.traits, child.traits)
    assert np.array_equal(parent.weights, child.weights)
    assert not np.shares_memory(parent.weights, child.weights)
    for _ in range(300):
        child = child.child(rng, 1)
        assert np.all(child.traits >= BOUNDS[:, 0])
        assert np.all(child.traits <= BOUNDS[:, 1])
        assert np.all(np.abs(child.weights) <= 2)


def test_energy_accounting_and_reproduction():
    world = World(Config(initial_population=1, max_population=2, max_resources=0, provider="mock", mutation_rate=0))
    parent = world.organisms[0]
    parent.energy = 100
    metabolism, efficiency = parent.genome.traits[3], parent.genome.traits[2]
    world.step()
    assert len(world.organisms) == 2
    child = world.organisms[1]
    assert child.parent == parent.id and child.generation == 1 and child.id != parent.id
    assert child.energy == 22
    assert parent.energy + child.energy == pytest.approx(100 - DT * metabolism / efficiency)
    assert np.array_equal(child.genome.weights, parent.genome.weights)
    assert world.births == 1
    world.step()
    assert len(world.organisms) == 2


def test_resource_consumption_and_death():
    world = World(Config(initial_population=1, max_population=1, max_resources=1, provider="mock"))
    organism = world.organisms[0]
    organism.energy = 10
    world.resources = [organism.position.copy()]
    world.step()
    assert organism.energy > 10
    organism.energy = 0.00001
    world.resources = []
    world.step()
    assert not world.organisms and world.deaths == 1


def test_population_and_resource_limits():
    world = World(Config(initial_population=5, max_population=6, max_resources=4, provider="mock"))
    for o in world.organisms:
        o.energy = 110
    for _ in range(30):
        world.step()
        assert len(world.organisms) <= 6
        assert len(world.resources) <= 4


def test_native_decisions_depend_on_weights_and_inputs():
    rng = np.random.default_rng(8)
    genome = Genome.random(rng)
    weights = np.tile(genome.weights, (2, 1))
    inputs = np.zeros((2, 5))
    inputs[1] = [0.8, 1, 0, 0.2, 0.1]
    decisions = NativeProvider().decide(inputs, weights)
    assert decisions.shape == (2, 4)
    assert not np.allclose(decisions[0], decisions[1])
    assert np.all((decisions[:, 2:] >= 0) & (decisions[:, 2:] <= 1))


def test_generation_measurements_include_births():
    world = World(Config(initial_population=1, max_population=2, max_resources=0, provider="mock"))
    world.organisms[0].energy = 100
    world.step()
    cohort = world.stats()["cohorts"][0]
    assert cohort["organism_seconds"] == pytest.approx(DT)
    assert cohort["births_per_second"] == pytest.approx(1 / DT)


def test_resource_energy_is_capped_and_accounted():
    from neural_genesis.simulation.world import MAX_ENERGY
    world = World(Config(initial_population=1, max_population=1, max_resources=1, provider="mock"))
    organism = world.organisms[0]
    organism.energy = MAX_ENERGY - 5
    organism.genome.traits[4] = MAX_ENERGY
    world.resources = [organism.position.copy()]
    world.step()
    assert organism.energy == MAX_ENERGY
    assert world.cohorts[0]["harvest"] < 6
