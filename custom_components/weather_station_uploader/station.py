"""The station: reads the sensors once for all services and checks the data."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MAX_AGE,
    CONF_QUALITY_CHECKS,
    CONF_RAIN_1H,
    CONF_RAIN_24H,
    CONF_RAIN_DAILY,
    CONF_RAIN_RATE,
    CONF_RAIN_TOTAL,
    DEFAULT_MAX_AGE,
)
from .measurement import Measurement, read_measurement
from .quality import STALE_KEYS, QualityChecker
from .rain import RainHistoryError, async_rain_from_counter

_LOGGER = logging.getLogger(__name__)

# Services uploading in the same minute share one reading
READ_CACHE = timedelta(seconds=30)

QUALITY_OK = "ok"
QUALITY_PROBLEM = "problem"


class Station:
    """Shared, checked readings of one weather station."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.config: dict[str, Any] = {**entry.data, **entry.options}
        self.issues: dict[str, str] = {}
        self.calculated_rain: dict[str, float | None] = {}
        self.rain_error: str | None = None
        self.last_read: datetime | None = None
        self.last_measurement: Measurement | None = None
        self._checker = QualityChecker()
        self._lock = asyncio.Lock()
        self._listeners: list[CALLBACK_TYPE] = []

    @property
    def rain_counter(self) -> str | None:
        return self.config.get(CONF_RAIN_TOTAL)

    @property
    def quality(self) -> str:
        return QUALITY_PROBLEM if self.issues else QUALITY_OK

    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    async def async_read(self) -> Measurement:
        """Return a checked reading (a copy: services may not share mutations)."""
        async with self._lock:
            now = dt_util.utcnow()
            if self.last_read is None or now - self.last_read > READ_CACHE:
                await self._async_refresh(now)
            assert self.last_measurement is not None
            return Measurement(**self.last_measurement.as_dict())

    async def _async_refresh(self, now: datetime) -> None:
        m = read_measurement(self.hass, self.config)

        if self.rain_counter:
            await self._async_rain(m, now)

        max_age_min = int(self.config.get(CONF_MAX_AGE, DEFAULT_MAX_AGE) or 0)
        ages: dict[str, timedelta | None] = {}
        for key in STALE_KEYS:
            state = self.hass.states.get(self.config.get(key) or "")
            ages[key] = now - state.last_reported if state else None
        issues = self._checker.check(
            m,
            now,
            ages,
            timedelta(minutes=max_age_min) if max_age_min > 0 else None,
            bool(self.config.get(CONF_QUALITY_CHECKS, True)),
        )
        if self.rain_error:
            issues["rain_total"] = self.rain_error
        if issues != self.issues:
            if issues:
                _LOGGER.warning("Weather station %s: dropped %s", self.entry.title, issues)
            elif self.issues:
                _LOGGER.info("Weather station %s: data is fine again", self.entry.title)
        self.issues = issues
        self.last_measurement = m
        self.last_read = now
        self._notify()

    async def _async_rain(self, m: Measurement, now: datetime) -> None:
        """Fill in the rain sums the user has no sensor for."""
        assert self.rain_counter
        try:
            h1, h24, today, rate = await async_rain_from_counter(
                self.hass, self.rain_counter, now
            )
        except RainHistoryError as err:
            self.rain_error = str(err)
            self.calculated_rain = {}
            return
        self.rain_error = None
        self.calculated_rain = {
            "rain_1h": h1,
            "rain_24h": h24,
            "rain_daily": today,
            "rain_rate": rate,
        }
        if not self.config.get(CONF_RAIN_1H):
            m.rain_1h = h1
        if not self.config.get(CONF_RAIN_24H):
            m.rain_24h = h24
        if not self.config.get(CONF_RAIN_DAILY):
            m.rain_daily = today
        if not self.config.get(CONF_RAIN_RATE):
            m.rain_rate = rate

    def diagnostics(self) -> dict[str, Any]:
        return {
            "quality": self.quality,
            "issues": self.issues,
            "calculated_rain": self.calculated_rain,
            "rain_error": self.rain_error,
            "last_read": self.last_read,
            "last_measurement": self.last_measurement.as_dict() if self.last_measurement else None,
        }
