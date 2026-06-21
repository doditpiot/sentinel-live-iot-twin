"""The telemetry the machines emit.

A healthy machine runs warm and steady. A failing one (think a bearing on its way
out) heats up and starts to shake, so both temperature and vibration climb
together. The detector is fitted on the healthy distribution, so a fault that
moves both at once stands out.
"""

import numpy as np

NORMAL_TEMP = (45.0, 2.0)    # mean, std  (deg C)
NORMAL_VIB = (0.30, 0.04)    # mean, std  (g)


def normal_reading(rng):
    return {
        "temperature": round(float(rng.normal(*NORMAL_TEMP)), 2),
        "vibration": round(float(rng.normal(*NORMAL_VIB)), 3),
    }


def fault_reading(rng, severity=1.0):
    return {
        "temperature": round(float(rng.normal(NORMAL_TEMP[0] + 12.0 * severity, 2.0)), 2),
        "vibration": round(float(rng.normal(NORMAL_VIB[0] + 0.45 * severity, 0.05)), 3),
    }


def features(reading):
    return [reading["temperature"], reading["vibration"]]


def sample_normal(n, seed=0):
    """A batch of healthy readings, for fitting the detector."""
    rng = np.random.default_rng(seed)
    return np.array([features(normal_reading(rng)) for _ in range(n)])
