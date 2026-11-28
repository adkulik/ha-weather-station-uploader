"""Upload-now button of each upload service."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WeatherUploaderConfigEntry
from .entity import UploadServiceEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherUploaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for subentry_id, service in entry.runtime_data.services.items():
        async_add_entities([UploadNowButton(service)], config_subentry_id=subentry_id)


class UploadNowButton(UploadServiceEntity, ButtonEntity):
    def __init__(self, service) -> None:
        super().__init__(service, "upload_now")

    async def async_press(self) -> None:
        await self.service.async_upload()
