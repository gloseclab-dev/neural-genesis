import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from neural_genesis.api.app import app
from neural_genesis.intelligence import cortex as module
from neural_genesis.intelligence.cortex import Adapter, Cortex, CortexConfig, Proposal, ProviderError
from neural_genesis.simulation.world import Config, World

VALID = '{"exploration":0.1,"resource_seeking":0.0,"resting":-0.1}'


@pytest.mark.parametrize("provider", ["openai", "gemini", "anthropic", "groq", "openrouter", "custom"])
def test_cloud_wire_formats(provider, monkeypatch):
    async def pin(base):
        return base, {}, {}
    monkeypatch.setattr(module, "pin_custom", pin)
    def handle(request):
        body = json.loads(request.content)
        assert "aggregate" in str(body)
        if provider == "gemini":
            assert request.headers["x-goog-api-key"] == "secret"
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": VALID}]}}]})
        if provider == "anthropic":
            assert request.headers["x-api-key"] == "secret"
            return httpx.Response(200, json={"content": [{"type": "text", "text": VALID}]})
        assert request.headers["authorization"] == "Bearer secret"
        return httpx.Response(200, json={"choices": [{"message": {"content": VALID}}]})
    config = CortexConfig(mode="cloud", provider=provider, model="test-model", api_key="secret",
                          consent=True, endpoint="https://example.com/v1" if provider == "custom" else "")
    result = asyncio.run(Adapter(httpx.MockTransport(handle)).call(config, {"aggregate": 1}))
    assert result.exploration == 0.1
    assert "secret" not in str(config.public())


def test_ollama_discovery_and_chat():
    def handle(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "test"}]})
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        assert body["stream"] is False
        assert body["format"]["additionalProperties"] is False
        assert set(body["format"]["required"]) == {"exploration", "resource_seeking", "resting"}
        return httpx.Response(200, json={"message": {"content": VALID}})
    async def run():
        adapter = Adapter(httpx.MockTransport(handle))
        config = CortexConfig(mode="local", provider="ollama", model="test")
        assert await adapter.call(config, discover=True) == ["test"]
        assert (await adapter.call(config)).resting == -0.1
    asyncio.run(run())


@pytest.mark.parametrize("value", ['{}', '{"exploration":1,"resource_seeking":0,"resting":0}',
    '{"exploration":0,"resource_seeking":0,"resting":0,"code":"x"}',
    '{"exploration":"0.1","resource_seeking":0,"resting":0}'])
def test_invalid_proposals(value):
    with pytest.raises(ValidationError):
        Proposal.model_validate_json(value)


def test_invalid_response_and_endpoints():
    adapter = Adapter(httpx.MockTransport(lambda _: httpx.Response(200, json={"message": {"content": "bad"}})))
    with pytest.raises(ProviderError, match="invalid_response"):
        asyncio.run(adapter.call(CortexConfig(mode="local", provider="ollama", model="test")))
    for endpoint in ("http://127.0.0.1", "https://127.0.0.1", "https://localhost", "https://example.com@127.0.0.1"):
        with pytest.raises(ValidationError):
            CortexConfig(mode="cloud", provider="custom", model="test", endpoint=endpoint, consent=True)
    with pytest.raises(ValidationError):
        CortexConfig(mode="cloud", provider="openai", model="test", api_key="secret")


def test_budget_timeout_and_fallback():
    class Timeout:
        async def call(self, *args):
            raise TimeoutError()
    async def run():
        cortex = Cortex(Timeout())
        config = CortexConfig(mode="local", provider="mock", model="mock", requests_per_minute=1)
        cortex.configure(config)
        world = World(Config(initial_population=1))
        cortex.schedule(world)
        await cortex.task
        assert cortex.status == "fallback" and world.strategy is None
        assert cortex.events[-1]["accepted"] is False
        assert cortex.request_count == 1
        with pytest.raises(ProviderError, match="budget_exhausted"):
            await cortex.invoke(config)
    asyncio.run(run())


def test_stale_and_nonblocking():
    class Delayed:
        async def call(self, *args):
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                return Proposal.model_validate_json(VALID)
    async def run():
        cortex = Cortex(Delayed())
        cortex.configure(CortexConfig(mode="local", provider="mock", model="mock"))
        world = World(Config(initial_population=1))
        cortex.schedule(world)
        task = cortex.task
        await asyncio.sleep(0)
        world.step()
        assert world.tick == 1 and not task.done()
        cortex.invalidate()
        await asyncio.gather(task, return_exceptions=True)
        assert world.strategy is None and not cortex.events
    asyncio.run(run())


def test_redaction_origin_and_mock_api():
    with TestClient(app, headers={"host": "127.0.0.1:8000"}) as client:
        assert client.post("/api/start", headers={"origin": "https://evil.example"}).status_code == 403
        invalid = client.put("/api/cortex", json={"mode": "cloud", "provider": "openai",
            "model": "test", "api_key": "secret-value", "consent": False})
        assert invalid.status_code == 422 and "secret-value" not in invalid.text
        result = client.put("/api/cortex", json={"mode": "local", "provider": "mock", "model": "mock"})
        assert result.status_code == 200
        assert client.post("/api/cortex/test", json={"mode": "local", "provider": "mock", "model": "mock"}).json()["status"] == "mock"
        assert client.get("/api/cortex").json()["config"]["has_key"] is False


def test_native_unchanged_and_mock_application():
    async def run():
        a, b = World(Config(seed=19)), World(Config(seed=19))
        cortex = Cortex()
        for _ in range(8):
            a.step()
            cortex.schedule(a)
            b.step()
        assert a.snapshot() == b.snapshot()
        cortex.configure(CortexConfig(mode="local", provider="mock", model="mock"))
        cortex.schedule(a)
        await cortex.task
        assert a.strategy is not None and cortex.events[-1]["tick"] == a.tick
        assert cortex.status == "mock"
    asyncio.run(run())


def test_explicit_cancellation():
    class Slow:
        async def call(self, *args):
            await asyncio.sleep(60)
    async def run():
        cortex = Cortex(Slow())
        cortex.configure(CortexConfig(mode="local", provider="mock", model="mock"))
        world = World(Config(initial_population=1))
        cortex.schedule(world)
        task = cortex.task
        await asyncio.sleep(0)
        cortex.cancel(world)
        await asyncio.gather(task, return_exceptions=True)
        assert cortex.status == "fallback"
        assert cortex.events[-1]["reason"] == "cancelled"
        assert world.strategy is None
    asyncio.run(run())
