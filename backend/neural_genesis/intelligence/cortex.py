"""Bounded, asynchronous strategy orchestration. No provider can access world objects."""
import asyncio
import ipaddress
import json
import re
import socket
import time
from collections import deque
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

Provider = Literal["ollama", "openai", "gemini", "anthropic", "groq", "openrouter", "custom", "mock"]
BASES = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "anthropic": "https://api.anthropic.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}
CLOUD = set(BASES) | {"custom"}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Proposal(StrictModel):
    exploration: float = Field(ge=-0.25, le=0.25, strict=True)
    resource_seeking: float = Field(ge=-0.25, le=0.25, strict=True)
    resting: float = Field(ge=-0.25, le=0.25, strict=True)


class Interpretation(StrictModel):
    interpretation: str = Field(min_length=1, max_length=1500)


class CortexConfig(StrictModel):
    mode: Literal["native", "local", "cloud"] = "native"
    provider: Provider = "ollama"
    model: str = Field(default="", max_length=160, pattern=r"^[a-zA-Z0-9_.:/-]*$")
    endpoint: str = Field(default="", max_length=240)
    api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    consent: bool = False
    interval: float = Field(default=30, ge=10, le=3600)
    requests_per_minute: int = Field(default=4, ge=1, le=30)

    @model_validator(mode="after")
    def validate_mode(self):
        if ".." in self.model or self.model.startswith("/") or "//" in self.model:
            raise ValueError("Invalid model identifier")
        if self.mode == "local" and self.provider not in ("ollama", "mock"):
            raise ValueError("Local mode requires Ollama or mock")
        if self.mode == "cloud" and self.provider not in CLOUD:
            raise ValueError("Cloud mode requires a cloud provider")
        if self.mode == "cloud" and not self.consent:
            raise ValueError("Cloud data transmission requires consent")
        if self.mode != "native" and not self.model and not (self.mode == "local" and self.provider == "ollama"):
            raise ValueError("A model identifier is required")
        if self.mode == "cloud" and self.provider != "custom" and not self.api_key:
            raise ValueError("An API key is required")
        if self.mode == "local" and self.provider == "ollama":
            local_base(self.endpoint or "http://127.0.0.1:11434")
        if self.mode == "cloud" and self.provider == "custom":
            custom_base(self.endpoint)
        return self

    def public(self):
        return {**self.model_dump(), "has_key": bool(self.api_key)}


def local_base(value):
    u = urlsplit(value)
    if (u.scheme != "http" or u.hostname not in ("localhost", "127.0.0.1", "::1")
            or u.username or u.password or u.path not in ("", "/") or u.query or u.fragment):
        raise ValueError("Ollama endpoint must be a loopback HTTP origin")
    try:
        port = u.port or 11434
    except ValueError:
        raise ValueError("Invalid endpoint port") from None
    host = "[::1]" if u.hostname == "::1" else "127.0.0.1"
    return f"http://{host}:{port}"


def custom_base(value):
    u = urlsplit(value)
    try:
        port = u.port
    except ValueError:
        raise ValueError("Invalid endpoint port") from None
    try:
        address = ipaddress.ip_address(u.hostname or "")
    except ValueError:
        address = None
    if (u.scheme != "https" or not u.hostname or u.username or u.password or u.query
            or u.fragment or port not in (None, 443) or (address and not address.is_global)
            or not re.fullmatch(r"[a-zA-Z0-9.-]+", u.hostname) or u.hostname.lower() == "localhost"
            or not re.fullmatch(r"(/[a-zA-Z0-9_-]+)*/?", u.path)):
        raise ValueError("Custom endpoint must be a public HTTPS base URL")
    return value.rstrip("/")


async def pin_custom(base):
    """Resolve once and connect to that public IP with the original TLS name."""
    u = urlsplit(custom_base(base))
    infos = await asyncio.get_running_loop().getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    addresses = [info[4][0] for info in infos]
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
        raise ValueError("Endpoint resolves to a non-public address")
    ip = addresses[0]
    host = f"[{ip}]" if ":" in ip else ip
    return f"https://{host}{u.path}", {"Host": u.netloc}, {"sni_hostname": u.hostname}


PROMPT = ('Return only a JSON object with exactly three numeric fields: exploration, '
          'resource_seeking, resting. Each must be between -0.25 and 0.25. '
          'These are small global movement adjustments. Use only the supplied aggregate simulation data. '
          'For example, {"exploration":0.05,"resource_seeking":0.0,"resting":-0.05}. No markdown.')


class ProviderError(Exception):
    def __init__(self, reason, retryable=False, retry_after=0.5):
        self.reason, self.retryable = reason, retryable
        self.retry_after = retry_after
        super().__init__(reason)


class Adapter:
    """Provider-specific wire formats with bounded response bodies and no redirects."""
    def __init__(self, transport=None):
        self.transport = transport

    async def call(self, config, summary=None, discover=False, interpret=False):
        if config.provider == "mock":
            if interpret:
                return Interpretation(interpretation="Mock interpretation. Compare paired measurements and their uncertainty.")
            return ["mock"] if discover else Proposal(exploration=0.05, resource_seeking=0.0, resting=0.0)
        provider = config.provider
        key = config.api_key.get_secret_value() if config.api_key else ""
        headers, extensions = {}, {}
        if provider == "ollama":
            base = local_base(config.endpoint or "http://127.0.0.1:11434")
        elif provider == "custom":
            base, headers, extensions = await pin_custom(config.endpoint)
        else:
            base = BASES[provider]
        method = "POST"
        instruction = ('Return only JSON with one string field "interpretation". Interpret the supplied '
                       'simulation measurements cautiously. State uncertainty and do not claim causation.') if interpret else PROMPT
        prompt = instruction + "\n" + json.dumps(summary or {}, separators=(",", ":"), allow_nan=False)
        if provider == "ollama" and discover:
            url, method, payload = base + "/api/tags", "GET", None
        elif provider == "ollama":
            url = base + "/api/chat"
            payload = {"model": config.model, "stream": False, "format": (Interpretation if interpret else Proposal).model_json_schema(),
                       "messages": [{"role": "user", "content": prompt}],
                       "options": {"num_predict": 128, "temperature": 0}}
        elif provider == "gemini":
            url = base + "/models/" + config.model + ":generateContent"
            headers["x-goog-api-key"] = key
            payload = {"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 256}}
        elif provider == "anthropic":
            url = base + "/messages"
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
            payload = {"model": config.model, "max_tokens": 256, "messages": [{"role": "user", "content": prompt}]}
        else:
            url = base + "/chat/completions"
            if key:
                headers["Authorization"] = "Bearer " + key
            payload = {"model": config.model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 256}
            if provider == "openai":
                payload["max_completion_tokens"] = payload.pop("max_tokens")
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=15, trust_env=False,
                                         follow_redirects=False) as client:
                async with client.stream(method, url, headers=headers, json=payload, extensions=extensions) as response:
                    if response.status_code >= 300:
                        try:
                            delay = min(5, max(0.5, float(response.headers.get("retry-after", "0.5"))))
                        except ValueError:
                            delay = 0.5
                        raise ProviderError("rate_limited" if response.status_code == 429 else "http_error",
                                            response.status_code == 429 or response.status_code >= 500, delay)
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > 65536:
                            raise ProviderError("response_too_large")
            obj = json.loads(data)
            if discover:
                return [str(m["name"])[:160] for m in obj["models"][:100]]
            if provider == "ollama":
                content = obj["message"]["content"]
            elif provider == "gemini":
                content = obj["candidates"][0]["content"]["parts"][0]["text"]
            elif provider == "anthropic":
                content = next((x["text"] for x in obj["content"] if x["type"] == "text"), "")
            else:
                content = obj["choices"][0]["message"]["content"]
            return (Interpretation if interpret else Proposal).model_validate_json(content)
        except ProviderError:
            raise
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("timeout", True) from None
        except httpx.HTTPError:
            raise ProviderError("connection_error", True) from None
        except (ValueError, KeyError, IndexError, TypeError, StopIteration):
            raise ProviderError("invalid_response") from None


class Cortex:
    def __init__(self, adapter=None):
        self.adapter = adapter or Adapter()
        self.config = CortexConfig()
        self.events = deque(maxlen=100)
        self.requests = deque()
        self.request_count = 0
        self.task = None
        self.epoch = 0
        self.next_update = 0
        self.strategy = None
        self.status = "native"
        self.latency_ms = None
        self.lock = asyncio.Lock()

    def invalidate(self):
        self.epoch += 1
        if self.task:
            self.task.cancel()
        self.task = None
        self.strategy = None
        self.next_update = 0
        self.events.clear()
        self.latency_ms = None
        self.status = "native" if self.config.mode == "native" else "idle"

    def configure(self, config):
        self.invalidate()
        self.config = config
        self.status = "native" if config.mode == "native" else "idle"

    def cancel(self, world):
        if self.task:
            self.epoch += 1
            self.task.cancel()
            self.task = None
            self.strategy = world.strategy = None
            self.status = "fallback"
            self.next_update = time.monotonic() + self.config.interval
            self.events.append({"tick": world.tick, "accepted": False, "reason": "cancelled", "proposal": None})

    def reserve(self, limit):
        now = time.monotonic()
        while self.requests and self.requests[0] <= now - 60:
            self.requests.popleft()
        if len(self.requests) >= limit:
            raise ProviderError("budget_exhausted")
        self.requests.append(now)
        self.request_count += 1

    async def invoke(self, config, summary=None, discover=False, interpret=False):
        if self.lock.locked():
            raise ProviderError("request_in_progress")
        async with self.lock:
            return await self._invoke(config, summary, discover, interpret)

    async def _invoke(self, config, summary=None, discover=False, interpret=False):
        for attempt in range(2):
            self.reserve(config.requests_per_minute)
            try:
                call = self.adapter.call(config, summary, discover, interpret=True) if interpret else self.adapter.call(config, summary, discover)
                return await asyncio.wait_for(call, timeout=15)
            except TimeoutError:
                error = ProviderError("timeout", True)
            except ProviderError as exc:
                error = exc
            except (ValueError, OSError):
                error = ProviderError("endpoint_error")
            except Exception:
                error = ProviderError("provider_error")
            if not error.retryable or attempt:
                raise error
            await asyncio.sleep(error.retry_after)

    def schedule(self, world):
        if self.config.mode == "native" or self.task or time.monotonic() < self.next_update:
            return
        epoch, config = self.epoch, self.config
        stats = world.stats()
        energies = [o.energy for o in world.organisms]
        traits = [o.genome.traits for o in world.organisms]
        import numpy as np
        summary = {"tick": world.tick, "population": stats["population"], "resources": stats["resources"],
                   "energy": {"min": min(energies, default=0), "max": max(energies, default=0),
                              "mean": stats["mean_energy"]},
                   "genome_trait_means": np.mean(traits, axis=0).tolist() if traits else [],
                   "births": stats["births"], "deaths": stats["deaths"],
                   "births_per_second": stats["births"] / max(0.1, world.tick * 0.1),
                   "deaths_per_second": stats["deaths"] / max(0.1, world.tick * 0.1),
                   "max_generation": stats["max_generation"], "mean_generation": stats["mean_generation"],
                   "environment": {"width": world.config.width, "height": world.config.height,
                                   "resource_capacity": world.config.max_resources}}
        self.next_update = time.monotonic() + config.interval

        async def work():
            start = time.monotonic()
            try:
                proposal = await self.invoke(config, summary)
                if epoch != self.epoch:
                    return
                self.strategy = proposal
                world.strategy = proposal
                self.status = "mock" if config.provider == "mock" else "connected"
                self.events.append({"tick": world.tick, "accepted": True, "reason": "validated",
                                    "proposal": proposal.model_dump()})
            except ProviderError as exc:
                if epoch != self.epoch:
                    return
                self.strategy = None
                world.strategy = None
                self.status = "fallback"
                self.events.append({"tick": world.tick, "accepted": False, "reason": exc.reason, "proposal": None})
            except Exception:
                if epoch == self.epoch:
                    self.strategy = world.strategy = None
                    self.status = "fallback"
                    self.events.append({"tick": world.tick, "accepted": False, "reason": "provider_error", "proposal": None})
            finally:
                if epoch == self.epoch:
                    self.latency_ms = round((time.monotonic() - start) * 1000, 1)
                    self.task = None
        self.task = asyncio.create_task(work())

    def public(self):
        return {"config": self.config.public(), "status": self.status, "requests": self.request_count,
                "latency_ms": self.latency_ms, "fallback": self.status == "fallback",
                "events": list(self.events)}
