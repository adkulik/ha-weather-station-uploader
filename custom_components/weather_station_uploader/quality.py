"""Data quality checks: stale sensors, impossible values and sudden jumps."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .measurement import Measurement

# Plausible ranges, metric (min, max)
RANGES: dict[str, tuple[float, float]] = {
    "temperature": (-60.0, 60.0),
    "indoor_temperature": (-40.0, 60.0),
    "humidity": (1.0, 100.0),
    "pressure": (870.0, 1090.0),
    "pressure_absolute": (500.0, 1100.0),
    "wind_direction": (0.0, 360.0),
    "wind_speed": (0.0, 75.0),
    "wind_gust": (0.0, 100.0),
    "rain_1h": (0.0, 300.0),
    "rain_rate": (0.0, 1000.0),
    "rain_24h": (0.0, 1500.0),
    "rain_daily": (0.0, 1500.0),
    "rain_total": (0.0, 1e7),
    "solar_radiation": (0.0, 2000.0),
    "uv_index": (0.0, 20.0),
}

# Only values that keep changing in real weather are checked for staleness:
# humidity can sit at 100 % in fog, wind at 0 in calm, sun and UV at 0 all night
STALE_KEYS: tuple[str, ...] = ("temperature", "pressure", "pressure_absolute")

# Largest believable change between two readings at most SPIKE_WINDOW apart
SPIKES: dict[str, float] = {
    "temperature": 8.0,
    "pressure": 6.0,
    "pressure_absolute": 6.0,
}
SPIKE_WINDOW = timedelta(minutes=15)


@dataclass(slots=True)
class _Good:
    value: float
    at: datetime


class QualityChecker:
    """Drops bad values from a Measurement and says why."""

    def __init__(self) -> None:
        self._last_good: dict[str, _Good] = {}

    def check(
        self,
        m: Measurement,
        now: datetime,
        ages: dict[str, timedelta | None],
        max_age: timedelta | None,
        plausibility: bool,
    ) -> dict[str, str]:
        """Clear the bad fields of m in place; return {field: reason}."""
        issues: dict[str, str] = {}

        if max_age is not None:
            for key in STALE_KEYS:
                age = ages.get(key)
                if getattr(m, key) is not None and age is not None and age > max_age:
                    issues[key] = f"stale: no update for {int(age.total_seconds() // 60)} min"
                    setattr(m, key, None)

        if plausibility:
            for key, (low, high) in RANGES.items():
                value = getattr(m, key)
                if value is not None and not low <= value <= high:
                    issues[key] = f"out of range: {value:g}"
                    setattr(m, key, None)
            if (
                m.wind_speed is not None
                and m.wind_gust is not None
                and m.wind_gust + 0.1 < m.wind_speed
            ):
                issues["wind_gust"] = f"gust {m.wind_gust:g} below wind speed {m.wind_speed:g}"
                m.wind_gust = None
            for key, limit in SPIKES.items():
                value = getattr(m, key)
                if value is None:
                    continue
                good = self._last_good.get(key)
                if good and now - good.at <= SPIKE_WINDOW and abs(value - good.value) > limit:
                    issues[key] = f"jump from {good.value:g} to {value:g}"
                    setattr(m, key, None)
                    continue
                self._last_good[key] = _Good(value, now)
        return issues
