"""Diagnostics, with credentials redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import WeatherUploaderConfigEntry
from .const import CONF_KEY, CONF_SERVICE, CONF_STATION_ID, CONF_STATION_NAME

TO_REDACT = {CONF_KEY, CONF_STATION_ID, CONF_STATION_NAME, "latitude", "longitude"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WeatherUploaderConfigEntry
) -> dict[str, Any]:
    return {
        "sensors": {**entry.data, **entry.options},
        "station": entry.runtime_data.station.diagnostics(),
        "services": {
            # Keyed by service and position: the subentry title holds the
            # station ID, which for some services is the account user name.
            f"{subentry.data.get(CONF_SERVICE, 'service')}_{index}": {
                "config": async_redact_data(dict(subentry.data), TO_REDACT),
                "runtime": entry.runtime_data.services[sid].diagnostics()
                if sid in entry.runtime_data.services
                else None,
            }
            for index, (sid, subentry) in enumerate(entry.subentries.items(), 1)
        },
    }
