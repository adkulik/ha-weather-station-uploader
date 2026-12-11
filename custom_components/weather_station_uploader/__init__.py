"""Weather Station Uploader: send a weather station's data to several weather networks."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import SUBENTRY_TYPE_SERVICE
from .station import Station
from .uploader import UploadService

PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]


@dataclass
class RuntimeData:
    """The station and its upload services (keyed by subentry id)."""

    station: Station
    services: dict[str, UploadService] = field(default_factory=dict)


type WeatherUploaderConfigEntry = ConfigEntry[RuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> bool:
    """Set up one station with its upload services."""
    station = Station(hass, entry)
    entry.runtime_data = RuntimeData(
        station,
        {
            subentry_id: UploadService(hass, entry, subentry, station)
            for subentry_id, subentry in entry.subentries.items()
            if subentry.subentry_type == SUBENTRY_TYPE_SERVICE
        },
    )
    entry.async_on_unload(station.async_start())
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for service in entry.runtime_data.services.values():
        service.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> bool:
    """Stop the timers and unload the platforms."""
    for service in entry.runtime_data.services.values():
        service.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> None:
    """Reload when sensors or services change."""
    await hass.config_entries.async_reload(entry.entry_id)
