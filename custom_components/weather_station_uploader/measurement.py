"""Read the station's sensors into one metric snapshot."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math

from homeassistant.const import (
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.unit_conversion import (
    DistanceConverter,
    PressureConverter,
    SpeedConverter,
    TemperatureConverter,
)

from .const import (
    CONF_HUMIDITY,
    CONF_INDOOR_TEMPERATURE,
    CONF_PRESSURE,
    CONF_PRESSURE_ABSOLUTE,
    CONF_RAIN_1H,
    CONF_RAIN_RATE,
    CONF_RAIN_24H,
    CONF_RAIN_DAILY,
    CONF_RAIN_TOTAL,
    CONF_SOLAR_RADIATION,
    CONF_TEMPERATURE,
    CONF_UV_INDEX,
    CONF_WIND_DIRECTION,
    CONF_WIND_GUST,
    CONF_WIND_SPEED,
)

# Compass points, English and Hungarian
COMPASS: dict[str, float] = {
    "n": 0.0, "nne": 22.5, "ne": 45.0, "ene": 67.5,
    "e": 90.0, "ese": 112.5, "se": 135.0, "sse": 157.5,
    "s": 180.0, "ssw": 202.5, "sw": 225.0, "wsw": 247.5,
    "w": 270.0, "wnw": 292.5, "nw": 315.0, "nnw": 337.5,
    "é": 0.0, "ék": 45.0, "k": 90.0, "dk": 135.0,
    "d": 180.0, "dny": 225.0, "ny": 270.0, "ény": 315.0,
}

# Unit spellings HA's converters don't know
_UNIT_ALIASES = {
    "°c": UnitOfTemperature.CELSIUS, "c": UnitOfTemperature.CELSIUS,
    "°f": UnitOfTemperature.FAHRENHEIT, "f": UnitOfTemperature.FAHRENHEIT,
    "k": UnitOfTemperature.KELVIN,
    "kph": UnitOfSpeed.KILOMETERS_PER_HOUR, "km/h": UnitOfSpeed.KILOMETERS_PER_HOUR,
    "m/s": UnitOfSpeed.METERS_PER_SECOND, "mph": UnitOfSpeed.MILES_PER_HOUR,
    "mi/h": UnitOfSpeed.MILES_PER_HOUR, "kn": UnitOfSpeed.KNOTS, "kt": UnitOfSpeed.KNOTS,
    "hpa": UnitOfPressure.HPA, "mbar": UnitOfPressure.MBAR, "kpa": UnitOfPressure.KPA,
    "pa": UnitOfPressure.PA, "inhg": UnitOfPressure.INHG, "mmhg": UnitOfPressure.MMHG,
    "psi": UnitOfPressure.PSI,
    "mm": UnitOfLength.MILLIMETERS, "cm": UnitOfLength.CENTIMETERS,
    "in": UnitOfLength.INCHES, "inch": UnitOfLength.INCHES,
}

LUX_PER_WM2 = 126.7


@dataclass(slots=True)
class Measurement:
    """One snapshot of the station, always metric. None = not available."""

    temperature: float | None = None  # °C
    humidity: float | None = None  # %
    pressure: float | None = None  # hPa (sea level)
    pressure_absolute: float | None = None  # hPa (station level)
    indoor_temperature: float | None = None  # °C
    wind_direction: float | None = None  # degrees
    wind_speed: float | None = None  # m/s
    wind_gust: float | None = None  # m/s
    # Highest gust of the last 10 / 5 minutes, filled in by the upload service
    wind_gust_10m: float | None = None  # m/s
    wind_gust_5m: float | None = None  # m/s
    rain_1h: float | None = None  # mm
    rain_rate: float | None = None  # mm/h
    rain_24h: float | None = None  # mm
    rain_daily: float | None = None  # mm
    rain_total: float | None = None  # mm
    solar_radiation: float | None = None  # W/m²
    uv_index: float | None = None

    @property
    def dew_point(self) -> float | None:
        """Dew point in °C (Magnus formula)."""
        if self.temperature is None or not self.humidity or self.humidity <= 0:
            return None
        t = self.temperature
        a = math.log(self.humidity / 100) + 17.62 * t / (243.12 + t)
        return 243.12 * a / (17.62 - a)

    def as_dict(self) -> dict[str, float | None]:
        """Return the values for diagnostics."""
        return asdict(self)


def _number(hass: HomeAssistant, entity_id: str | None) -> tuple[float, str] | None:
    """Return (value, normalized unit) of a numeric entity, or None."""
    if not entity_id or (state := hass.states.get(entity_id)) is None:
        return None
    return _state_number(state)


def _state_number(state: State) -> tuple[float, str] | None:
    """Return (value, normalized unit) of a numeric state, or None."""
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    unit = str(state.attributes.get("unit_of_measurement") or "").strip()
    return value, _UNIT_ALIASES.get(unit.lower(), unit)


def _convert(converter, value: float, unit: str, default_unit: str, target: str) -> float:
    try:
        return converter.convert(value, unit or default_unit, target)
    except HomeAssistantError:
        # Unknown unit: assume the metric default, like the blueprint did
        return converter.convert(value, default_unit, target)


def speed_from_state(state: State | None) -> float | None:
    """A wind speed state in m/s (km/h when it has no unit), or None."""
    if state is None or (r := _state_number(state)) is None:
        return None
    return _convert(SpeedConverter, r[0], r[1], UnitOfSpeed.KILOMETERS_PER_HOUR, UnitOfSpeed.METERS_PER_SECOND)


def read_measurement(hass: HomeAssistant, sensors: dict[str, str]) -> Measurement:
    """Read every configured sensor and convert it to metric."""
    m = Measurement()

    def temp(key: str) -> float | None:
        if (r := _number(hass, sensors.get(key))) is None:
            return None
        return _convert(TemperatureConverter, r[0], r[1], UnitOfTemperature.CELSIUS, UnitOfTemperature.CELSIUS)

    def speed(key: str) -> float | None:
        if (r := _number(hass, sensors.get(key))) is None:
            return None
        return _convert(SpeedConverter, r[0], r[1], UnitOfSpeed.KILOMETERS_PER_HOUR, UnitOfSpeed.METERS_PER_SECOND)

    def rain(key: str) -> float | None:
        if (r := _number(hass, sensors.get(key))) is None:
            return None
        return _convert(DistanceConverter, r[0], r[1], UnitOfLength.MILLIMETERS, UnitOfLength.MILLIMETERS)

    m.temperature = temp(CONF_TEMPERATURE)
    m.indoor_temperature = temp(CONF_INDOOR_TEMPERATURE)
    if (r := _number(hass, sensors.get(CONF_HUMIDITY))) is not None:
        m.humidity = r[0]
    if (r := _number(hass, sensors.get(CONF_PRESSURE))) is not None:
        m.pressure = _convert(PressureConverter, r[0], r[1], UnitOfPressure.HPA, UnitOfPressure.HPA)
    if (r := _number(hass, sensors.get(CONF_PRESSURE_ABSOLUTE))) is not None:
        m.pressure_absolute = _convert(
            PressureConverter, r[0], r[1], UnitOfPressure.HPA, UnitOfPressure.HPA
        )

    # Wind direction: degrees or a compass point
    if (entity_id := sensors.get(CONF_WIND_DIRECTION)) and (st := hass.states.get(entity_id)):
        raw = str(st.state).strip().lower()
        try:
            m.wind_direction = float(raw) % 360
        except ValueError:
            m.wind_direction = COMPASS.get(raw)
    m.wind_speed = speed(CONF_WIND_SPEED)
    m.wind_gust = speed(CONF_WIND_GUST)

    m.rain_1h = rain(CONF_RAIN_1H)
    m.rain_24h = rain(CONF_RAIN_24H)
    m.rain_daily = rain(CONF_RAIN_DAILY)
    if (r := _number(hass, sensors.get(CONF_RAIN_RATE))) is not None:
        # mm/h or in/h
        m.rain_rate = r[0] * 25.4 if r[1].lower().startswith("in") else r[0]
    m.rain_total = rain(CONF_RAIN_TOTAL)

    if (r := _number(hass, sensors.get(CONF_SOLAR_RADIATION))) is not None:
        m.solar_radiation = r[0] / LUX_PER_WM2 if r[1].lower() in ("lx", "lux") else r[0]
    if (r := _number(hass, sensors.get(CONF_UV_INDEX))) is not None:
        m.uv_index = r[0]
    return m
