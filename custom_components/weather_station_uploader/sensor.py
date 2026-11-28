"""Status sensors of each upload service."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfPrecipitationDepth, UnitOfVolumetricFlux
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WeatherUploaderConfigEntry
from .const import SERVICE_LOGOS
from .entity import StationEntity, UploadServiceEntity
from .station import QUALITY_OK, QUALITY_PROBLEM, Station
from .uploader import STATUSES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WeatherUploaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    station = entry.runtime_data.station
    station_entities: list[SensorEntity] = [DataQualitySensor(station)]
    if station.rain_counter:
        station_entities += [
            CalculatedRainSensor(station, key) for key in ("rain_1h", "rain_24h", "rain_daily")
        ]
        station_entities.append(CalculatedRainRateSensor(station))
    async_add_entities(station_entities)
    for subentry_id, service in entry.runtime_data.services.items():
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


class DataQualitySensor(StationEntity, SensorEntity):
    """OK, or which sensors were dropped and why."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [QUALITY_OK, QUALITY_PROBLEM]

    def __init__(self, station: Station) -> None:
        super().__init__(station, "data_quality")

    @property
    def native_value(self) -> str | None:
        return self.station.quality if self.station.last_read else None

    @property
    def extra_state_attributes(self) -> dict:
        return {"issues": self.station.issues, "last_check": self.station.last_read}


class CalculatedRainSensor(StationEntity, SensorEntity):
    """Rain sums calculated from the rain counter."""

    _attr_device_class = SensorDeviceClass.PRECIPITATION
    _attr_native_unit_of_measurement = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_suggested_display_precision = 1
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, station: Station, key: str) -> None:
        super().__init__(station, f"calculated_{key}")
        self._key = key

    @property
    def native_value(self) -> float | None:
        return self.station.calculated_rain.get(self._key)


class CalculatedRainRateSensor(StationEntity, SensorEntity):
    """Rain rate from the counter: the last 10 minutes, scaled to an hour."""

    _attr_device_class = SensorDeviceClass.PRECIPITATION_INTENSITY
    _attr_native_unit_of_measurement = UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR
    _attr_suggested_display_precision = 1
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, station: Station) -> None:
        super().__init__(station, "calculated_rain_rate")

    @property
    def native_value(self) -> float | None:
        return self.station.calculated_rain.get("rain_rate")
