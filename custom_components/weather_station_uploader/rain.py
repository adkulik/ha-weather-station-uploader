"""Rain over the last hour, the last 24 hours and today, from a rain counter."""

from __future__ import annotations

from datetime import datetime, timedelta
from functools import partial
import math

from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .measurement import _UNIT_ALIASES


class RainHistoryError(Exception):
    """The counter's history could not be read."""


def window_sums(
    samples: list[tuple[datetime, float]], starts: list[datetime]
) -> list[float]:
    """Rain since each start: the sum of the counter's increases after it.

    A drop means the counter was reset (new battery, device restart); the
    value after the drop is then counted as rain fallen since the reset.
    """
    sums = [0.0] * len(starts)
    for (_, before), (at, after) in zip(samples, samples[1:]):
        delta = after - before
        if delta < 0:
            delta = after
        if delta <= 0:
            continue
        for i, start in enumerate(starts):
            if at > start:
                sums[i] += delta
    return [round(s, 2) for s in sums]


def _to_mm(state: State) -> float | None:
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "").strip()
    unit = _UNIT_ALIASES.get(unit.lower(), unit) or UnitOfLength.MILLIMETERS
    try:
        return DistanceConverter.convert(value, unit, UnitOfLength.MILLIMETERS)
    except HomeAssistantError:
        return value


# Rain rate = rain in the last RATE_WINDOW, scaled to one hour
RATE_WINDOW = timedelta(minutes=10)


async def async_rain_from_counter(
    hass: HomeAssistant, entity_id: str, now: datetime | None = None
) -> tuple[float, float, float, float]:
    """Return (last hour, last 24 hours, since local midnight) in mm, and the rate in mm/h."""
    try:
        from homeassistant.components.recorder import get_instance, history
    except ImportError as err:  # pragma: no cover - recorder is always there in HA
        raise RainHistoryError("recorder not available") from err

    now = now or dt_util.utcnow()
    start = now - timedelta(hours=24)
    try:
        states = await get_instance(hass).async_add_executor_job(
            partial(
                history.state_changes_during_period,
                hass,
                start,
                now,
                entity_id,
                include_start_time_state=True,
            )
        )
    except (KeyError, HomeAssistantError) as err:
        raise RainHistoryError(f"no history: {err}") from err

    samples: list[tuple[datetime, float]] = []
    for state in states.get(entity_id, []):
        if (value := _to_mm(state)) is not None:
            samples.append((max(state.last_changed, start), value))
    if (current := hass.states.get(entity_id)) is not None and (
        value := _to_mm(current)
    ) is not None:
        samples.append((now, value))
    if len(samples) < 1:
        raise RainHistoryError("the rain counter has no history in the recorder")

    midnight = dt_util.start_of_local_day(dt_util.as_local(now))
    h1, h24, today, recent = window_sums(
        samples, [now - timedelta(hours=1), start, dt_util.as_utc(midnight), now - RATE_WINDOW]
    )
    rate = round(recent * (timedelta(hours=1) / RATE_WINDOW), 1)
    return h1, h24, today, rate
