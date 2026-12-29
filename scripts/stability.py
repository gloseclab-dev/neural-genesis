"""Measure a seeded native simulation and its bounded observer over many ticks."""
import argparse
import hashlib
import json
import time

from neural_genesis.scientist.observer import Observer
from neural_genesis.simulation.world import Config, World


def run(ticks, seed, population):
    world = World(Config(seed=seed, initial_population=population,
                         max_population=max(population, 100), max_resources=80))
    observer = Observer(world)
    start = time.perf_counter()
    for _ in range(ticks):
        world.step()
        observer.observe(world)
        if len(world.organisms) > world.config.max_population or len(world.resources) > 80:
            raise RuntimeError("World bounds exceeded")
    elapsed = time.perf_counter() - start
    snapshot = world.snapshot()
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return {"ticks": ticks, "seed": seed, "initial_population": population,
            "seconds": round(elapsed, 3), "ticks_per_second": round(ticks / elapsed, 2),
            "final_population": len(world.organisms), "lineage_records": len(observer.lineage),
            "samples": len(observer.samples), "snapshot_sha256": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticks", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--population", type=int, default=50)
    args = parser.parse_args()
    if not (1 <= args.ticks <= 10000 and 0 <= args.seed < 2**32 and 1 <= args.population <= 150):
        parser.error("Use 1–10000 ticks, an unsigned 32-bit seed and 1–150 organisms.")
    print(json.dumps(run(args.ticks, args.seed, args.population), indent=2))
