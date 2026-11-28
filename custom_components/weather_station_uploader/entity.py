"""Base entity: one device per upload service."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, VERSION
from .station import Station
from .uploader import UploadService


class UploadServiceEntity(Entity):
    """Entity bound to one UploadService."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, service: UploadService, key: str) -> None:
        self.service = service
        self._attr_translation_key = key
        self._attr_unique_id = f"{service.subentry.subentry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, service.subentry.subentry_id)},
            name=service.subentry.title,
            manufacturer=service.service_name,
            model="Weather Station Uploader",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.service.async_add_listener(self.async_write_ha_state))


class StationEntity(Entity):
    """Entity of the station itself (data quality, calculated rain)."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, station: Station, key: str) -> None:
        self.station = station
        entry = station.entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Weather Station Uploader",
            model="Weather station",
            sw_version=VERSION,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.station.async_add_listener(self.async_write_ha_state))
