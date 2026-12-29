from typing import Protocol

import numpy as np

from neural_genesis.genetics.genome import INPUTS, HIDDEN, OUTPUTS


class DecisionProvider(Protocol):
    def decide(self, inputs: np.ndarray, weights: np.ndarray) -> np.ndarray: ...


class NativeProvider:
    """Batched feedforward network. Outputs are direction x/y, intensity and rest."""

    def decide(self, inputs, weights):
        a = INPUTS * HIDDEN
        b = a + HIDDEN
        c = b + HIDDEN * OUTPUTS
        hidden = np.tanh(np.einsum("ni,nij->nj", inputs, weights[:, :a].reshape(-1, INPUTS, HIDDEN))
                         + weights[:, a:b])
        raw = np.einsum("ni,nij->nj", hidden, weights[:, b:c].reshape(-1, HIDDEN, OUTPUTS))
        raw += weights[:, c:]
        raw[:, :2] = np.tanh(raw[:, :2])
        raw[:, 2:] = 1 / (1 + np.exp(-raw[:, 2:]))
        return raw


class MockProvider:
    """Deterministic test provider with stationary decisions."""

    def decide(self, inputs, weights):
        return np.tile([0.0, 0.0, 0.0, 1.0], (len(inputs), 1))


def make_provider(name: str) -> DecisionProvider:
    if name == "native":
        return NativeProvider()
    if name == "mock":
        return MockProvider()
    raise ValueError("Only native and mock providers are available in Phase 01")
