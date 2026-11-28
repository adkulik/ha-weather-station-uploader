"""Status sensors of each upload service."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WeatherUploaderConfigEntry
from .const import SERVICE_LOGOS
from .entity import UploadServiceEntity
from .uploader import STATUSES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherUploaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for subentry_id, service in entry.runtime_data.items():
        async_add_entities(
            [
                StatusSensor(service),
                LastSuccessSensor(service),
                LastErrorSensor(service),
                UploadsTodaySensor(service),
            ],
            config_subentry_id=subentry_id,
        )


class StatusSensor(UploadServiceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES

    def __init__(self, service) -> None:
        super().__init__(service, "status")
        self._attr_entity_picture = SERVICE_LOGOS[service.service]

    @property
    def native_value(self) -> str:
        return self.service.status

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "consecutive_failures": self.service.consecutive_failures,
            "last_attempt": self.service.last_attempt,
        }


class LastSuccessSensor(UploadServiceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, service) -> None:
        super().__init__(service, "last_success")

    @property
    def native_value(self):
        return self.service.last_success


class LastErrorSensor(UploadServiceEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, service) -> None:
        super().__init__(service, "last_error")

    @property
    def native_value(self) -> str | None:
        return self.service.last_error[:250] if self.service.last_error else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"last_response": self.service.last_response}


class UploadsTodaySensor(UploadServiceEntity, SensorEntity):
    _attr_state_class = SensorStateClass.TOTAL
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, service) -> None:
        super().__init__(service, "uploads_today")

    @property
    def native_value(self) -> int:
        return self.service.uploads_today
