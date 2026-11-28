"""Diagnostics, with credentials redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import WeatherUploaderConfigEntry
from .const import CONF_KEY, CONF_STATION_ID

TO_REDACT = {CONF_KEY, CONF_STATION_ID, "latitude", "longitude"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WeatherUploaderConfigEntry
) -> dict[str, Any]:
    return {
        "sensors": {**entry.data, **entry.options},
        "station": entry.runtime_data.station.diagnostics(),
        "services": {
            subentry.title: {
                "config": async_redact_data(dict(subentry.data), TO_REDACT),
                "runtime": entry.runtime_data.services[sid].diagnostics()
                if sid in entry.runtime_data.services
                else None,
            }
            for sid, subentry in entry.subentries.items()
        },
    }
