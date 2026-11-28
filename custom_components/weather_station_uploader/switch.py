"""Pause / resume switch of each upload service."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WeatherUploaderConfigEntry
from .entity import UploadServiceEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherUploaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for subentry_id, service in entry.runtime_data.services.items():
        async_add_entities([UploadSwitch(service)], config_subentry_id=subentry_id)


class UploadSwitch(UploadServiceEntity, SwitchEntity, RestoreEntity):
    def __init__(self, service) -> None:
        super().__init__(service, "upload")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == STATE_OFF:
            self.service.async_set_enabled(False)

    @property
    def is_on(self) -> bool:
        return self.service.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.service.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.service.async_set_enabled(False)
