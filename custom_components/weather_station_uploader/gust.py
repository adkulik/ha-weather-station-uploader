"""Keep the wind gusts between uploads, so a short peak isn't lost.

A service reads the station once per upload. The gust sensor can change several
times in between (an Ecowitt gateway pushes every 15-60 s), so the station
records every gust value and each service sends the highest one since its last
successful upload, looking back at most GUST_WINDOW.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta

GUST_WINDOW = timedelta(minutes=10)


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
