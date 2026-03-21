"""Human-like polling delay functions to avoid detection.

Uses sinusoidal drift to make polling intervals appear organic and non-periodic.
"""

from __future__ import annotations

import math
import random
import time

# Session start time for sinusoidal drift calculation
_session_start = time.time()


def poll_jitter(base_seconds: int, max_jitter: int) -> float:
    """Calculate the next polling interval with jitter and drift.

    Combines:
    - Base interval
    - Uniform random jitter [0, max_jitter]
    - Sinusoidal drift (+/-15% of base, period ~20 minutes) to avoid periodicity
    """
    elapsed = time.time() - _session_start
    drift_factor = math.sin(elapsed / 1200 * 2 * math.pi) * 0.15
    drifted_base = base_seconds * (1 + drift_factor)
    jitter = random.uniform(0, max_jitter)
    return drifted_base + jitter
