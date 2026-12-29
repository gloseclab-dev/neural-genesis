from dataclasses import dataclass

import numpy as np

INPUTS, HIDDEN, OUTPUTS = 5, 8, 4
WEIGHT_COUNT = INPUTS * HIDDEN + HIDDEN + HIDDEN * OUTPUTS + OUTPUTS
BOUNDS = np.array([[0.4, 3.0], [15.0, 110.0], [0.5, 2.0],
                   [0.15, 1.5], [55.0, 90.0]])


@dataclass
class Genome:
    traits: np.ndarray
    weights: np.ndarray

    @classmethod
    def random(cls, rng):
        return cls(rng.uniform(BOUNDS[:, 0], BOUNDS[:, 1]),
                   rng.uniform(-1, 1, WEIGHT_COUNT))

    def child(self, rng, rate):
        traits = self.traits.copy()
        mask = rng.random(len(traits)) < rate
        traits += mask * rng.normal(0, 0.1, len(traits)) * (BOUNDS[:, 1] - BOUNDS[:, 0])
        weights = self.weights.copy()
        weights += (rng.random(WEIGHT_COUNT) < rate) * rng.normal(0, 0.18, WEIGHT_COUNT)
        return Genome(np.clip(traits, BOUNDS[:, 0], BOUNDS[:, 1]), np.clip(weights, -2, 2))

    def describe(self):
        return dict(zip(("speed", "sensory_range", "efficiency", "metabolism",
                         "reproduction_threshold"), map(float, self.traits)))
