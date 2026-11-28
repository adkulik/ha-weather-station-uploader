"""Weather Station Uploader: send a weather station's data to several weather networks."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import SUBENTRY_TYPE_SERVICE
from .uploader import UploadService

PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]

type WeatherUploaderConfigEntry = ConfigEntry[dict[str, UploadService]]


async def async_setup_entry(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> bool:
    """Set up one station with its upload services."""
    entry.runtime_data = {
        subentry_id: UploadService(hass, entry, subentry)
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_TYPE_SERVICE
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for service in entry.runtime_data.values():
        service.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> bool:
    """Stop the timers and unload the platforms."""
    for service in entry.runtime_data.values():
        service.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: WeatherUploaderConfigEntry) -> None:
    """Reload when sensors or services change."""
    await hass.config_entries.async_reload(entry.entry_id)
