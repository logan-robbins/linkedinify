"""Human-like delay functions to avoid detection.

Uses truncated normal distributions and sinusoidal drift to make
polling intervals appear organic and non-periodic.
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
    - Sinusoidal drift (±15% of base, period ~20 minutes) to avoid periodicity
    """
    elapsed = time.time() - _session_start
    drift_factor = math.sin(elapsed / 1200 * 2 * math.pi) * 0.15
    drifted_base = base_seconds * (1 + drift_factor)
    jitter = random.uniform(0, max_jitter)
    return drifted_base + jitter


def action_delay() -> float:
    """Delay between individual actions (scroll, click, etc.).

    Truncated normal: mu=1.5s, sigma=0.7s, clamped to [0.5, 3.0]s.
    """
    delay = random.gauss(1.5, 0.7)
    return max(0.5, min(3.0, delay))


def typing_delay() -> float:
    """Per-keystroke delay in seconds.

    Normal distribution: mu=90ms, sigma=25ms, clamped to [50, 150]ms.
    """
    delay = random.gauss(0.09, 0.025)
    return max(0.05, min(0.15, delay))


def scroll_delay() -> float:
    """Delay after scrolling.

    Uniform [1.0, 4.0]s — simulates reading/scanning.
    """
    return random.uniform(1.0, 4.0)


def pre_comment_delay() -> float:
    """Delay before opening comment box — simulates reading the post.

    Truncated normal: mu=5s, sigma=2s, clamped to [2, 12]s.
    """
    delay = random.gauss(5.0, 2.0)
    return max(2.0, min(12.0, delay))
