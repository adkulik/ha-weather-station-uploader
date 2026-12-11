"""Keep the wind gusts between uploads, so a short peak isn't lost.

A service reads the station once per upload. The gust sensor can change several
times in between (an Ecowitt gateway pushes every 15-60 s), so the station
records every gust value and each service sends the highest one since its last
successful upload (or another window the service is set to), looking back at
most GUST_WINDOW.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta

# Values are kept for the longest upload interval (15 minutes)
GUST_WINDOW = timedelta(minutes=15)
SPEED_HISTORY = GUST_WINDOW


class GustTracker:
    """Recent gust values (m/s) with the time they were reported."""

    def __init__(self) -> None:
        self._samples: deque[tuple[datetime, float]] = deque()

    def add(self, value: float, at: datetime) -> None:
        self._samples.append((at, value))
        oldest = at - GUST_WINDOW
        while self._samples and self._samples[0][0] < oldest:
            self._samples.popleft()

    def peak(self, since: datetime, now: datetime) -> tuple[float | None, int]:
        """Highest gust reported after `since` (at most GUST_WINDOW ago), and how many."""
        start = max(since, now - GUST_WINDOW)
        values = [value for at, value in self._samples if at > start]
        return (max(values) if values else None), len(values)


class SpeedHistory:
    """Recent wind speed values (m/s), for a time-weighted average.

    A sensor only reports when its value changes, so each value counts for as
    long as it was the sensor's state, not once per report.
    """

    def __init__(self) -> None:
        self._samples: deque[tuple[datetime, float]] = deque()

    def add(self, value: float, at: datetime) -> None:
        self._samples.append((at, value))
        oldest = at - SPEED_HISTORY
        # keep the last value from before the window: it was valid at its start
        while len(self._samples) > 1 and self._samples[1][0] <= oldest:
            self._samples.popleft()

    def mean(self, now: datetime, window: timedelta) -> float | None:
        """Time-weighted mean over the last `window` (or the part of it we have seen)."""
        start = now - window
        total = 0.0
        span = 0.0
        samples = list(self._samples)
        for i, (at, value) in enumerate(samples):
            until = samples[i + 1][0] if i + 1 < len(samples) else now
            seconds = (min(until, now) - max(at, start)).total_seconds()
            if seconds > 0:
                total += value * seconds
                span += seconds
        if span <= 0:
            return samples[-1][1] if samples else None
        return total / span
