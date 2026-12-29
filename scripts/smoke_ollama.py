"""Exercise real loopback Ollama inference and fallback without downloading models."""
import argparse
import asyncio
import json
from time import perf_counter

from neural_genesis.intelligence.cortex import Cortex, CortexConfig
from neural_genesis.simulation.world import Config, World


async def main(model, endpoint):
    world = World(Config(initial_population=12, max_population=30, max_resources=20))
    cortex = Cortex()
    cortex.configure(CortexConfig(mode="local", provider="ollama", model=model, endpoint=endpoint))
    start = perf_counter()
    world.step()
    cortex.schedule(world)
    task = cortex.task
    steps = 0
    while task and not task.done():
        world.step()
        steps += 1
        await asyncio.sleep(.02)
    if task:
        await task
    print(json.dumps({"provider": "ollama", "model": model, "status": cortex.status,
                      "latency_ms": round((perf_counter() - start) * 1000, 1),
                      "ticks_during_inference": steps, "events": list(cortex.events)}))
    if not world.strategy or not cortex.events[-1]["accepted"]:
        raise SystemExit("Real proposal was not accepted.")
    world.step()
    cortex.configure(CortexConfig(mode="local", provider="ollama", model=model,
                                   endpoint="http://127.0.0.1:1", requests_per_minute=4))
    world.strategy = None
    cortex.schedule(world)
    if cortex.task:
        await cortex.task
    before = world.tick
    world.step()
    print(json.dumps({"unavailable_status": cortex.status, "native_step_completed": world.tick == before + 1,
                      "strategy_cleared": world.strategy is None, "events": list(cortex.events)}))
    if cortex.status != "fallback" or world.strategy is not None:
        raise SystemExit("Native fallback failed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="An already installed Ollama model")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    asyncio.run(main(args.model, args.endpoint))
