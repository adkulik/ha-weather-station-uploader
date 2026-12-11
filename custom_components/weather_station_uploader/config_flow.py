"""Config flow: a station (sensors) with upload services as subentries."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .const import (
    CONF_WIND,
    CONF_WIND_GUST_MODE,
    CONF_WIND_SPEED_MODE,
    FIXED_WIND_SERVICES,
    GUST_MODES,
    SPEED_MODES,
    wind_modes,
    CONF_MAX_AGE,
    CONF_QUALITY_CHECKS,
    DEFAULT_MAX_AGE,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_PRESSURE_ABSOLUTE,
    CONF_RAIN_RATE,
    CONF_STATION_NAME,
    SERVICE_CWOP,
    SERVICE_MIN_INTERVAL,
    SERVICE_OPENWEATHERMAP,
    SERVICES_WITHOUT_KEY,
    ACCOUNT_NORMAL,
    ACCOUNT_PRO,
    CONF_ACCOUNT_TYPE,
    CONF_HUMIDITY,
    CONF_INDOOR_TEMPERATURE,
    CONF_INTERVAL,
    CONF_KEY,
    CONF_PRESSURE,
    CONF_RAIN_1H,
    CONF_RAIN_24H,
    CONF_RAIN_DAILY,
    CONF_RAIN_TOTAL,
    CONF_SERVICE,
    CONF_SOLAR_RADIATION,
    CONF_STATION_ID,
    CONF_TEMPERATURE,
    CONF_UPLOAD_FORMAT,
    CONF_UV_INDEX,
    CONF_WIND_DIRECTION,
    CONF_WIND_GUST,
    CONF_WIND_SPEED,
    DEFAULT_INTERVAL,
    DOMAIN,
    FORMAT_IDOKEP,
    FORMAT_WU,
    INTERVALS,
    SENSOR_KEYS,
    SERVICE_IDOKEP,
    SERVICE_LOGOS,
    SERVICE_NAMES,
    SERVICE_HELP_URLS,
    SERVICE_SITES,
    OPTION_KEYS,
    SERVICES,
    SUBENTRY_TYPE_SERVICE,
)

from .protocols import URL_OWM_STATIONS

DEFAULT_NAME = "Weather station"


def _sensor(*device_classes: SensorDeviceClass) -> selector.EntitySelector:
    """Sensors of the given device classes; any sensor when none is given.

    The device_class key is left out when empty: an empty list would make the
    frontend hide every entity.
    """
    config = selector.EntitySelectorConfig(domain="sensor")
    if device_classes:
        config["device_class"] = [dc.value for dc in device_classes]
    return selector.EntitySelector(config)


# Many integrations (e.g. Ecowitt) use the generic "pressure" / "speed" classes
_PRESSURE = (SensorDeviceClass.ATMOSPHERIC_PRESSURE, SensorDeviceClass.PRESSURE)
_WIND = (SensorDeviceClass.WIND_SPEED, SensorDeviceClass.SPEED)
_RAIN = SensorDeviceClass.PRECIPITATION


SENSOR_SELECTORS: dict[str, selector.EntitySelector] = {
    CONF_TEMPERATURE: _sensor(SensorDeviceClass.TEMPERATURE),
    CONF_HUMIDITY: _sensor(SensorDeviceClass.HUMIDITY),
    CONF_PRESSURE: _sensor(*_PRESSURE),
    CONF_PRESSURE_ABSOLUTE: _sensor(*_PRESSURE),
    CONF_INDOOR_TEMPERATURE: _sensor(SensorDeviceClass.TEMPERATURE),
    CONF_WIND_DIRECTION: _sensor(SensorDeviceClass.WIND_DIRECTION),
    CONF_WIND_SPEED: _sensor(*_WIND),
    CONF_WIND_GUST: _sensor(*_WIND),
    CONF_RAIN_1H: _sensor(_RAIN),
    CONF_RAIN_RATE: _sensor(SensorDeviceClass.PRECIPITATION_INTENSITY),
    CONF_RAIN_24H: _sensor(_RAIN),
    CONF_RAIN_DAILY: _sensor(_RAIN),
    CONF_RAIN_TOTAL: _sensor(_RAIN),
    CONF_SOLAR_RADIATION: _sensor(SensorDeviceClass.IRRADIANCE, SensorDeviceClass.ILLUMINANCE),
    CONF_UV_INDEX: _sensor(),
}


def _sensors_schema(current: dict[str, Any]) -> vol.Schema:
    fields: dict[Any, Any] = {}
    for key in SENSOR_KEYS:
        marker = vol.Required if key == CONF_TEMPERATURE else vol.Optional
        fields[marker(key, description={"suggested_value": current.get(key)})] = (
            SENSOR_SELECTORS[key]
        )
    return vol.Schema(fields)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    """Keep the sensors that were filled in, and the data-quality options."""
    data = {k: v for k, v in user_input.items() if k in SENSOR_KEYS and v}
    data.update({k: user_input[k] for k in OPTION_KEYS if k in user_input})
    return data


def _options_schema(current: dict[str, Any]) -> vol.Schema:
    """Sensors, then the data-quality settings."""
    return _sensors_schema(current).extend(
        {
            vol.Required(
                CONF_MAX_AGE, default=int(current.get(CONF_MAX_AGE, DEFAULT_MAX_AGE))
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, max=1440, step=10, unit_of_measurement="min",
                    mode=selector.NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_QUALITY_CHECKS, default=bool(current.get(CONF_QUALITY_CHECKS, True))
            ): selector.BooleanSelector(),
        }
    )


class WeatherUploaderConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a station."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            name = user_input.pop(CONF_NAME, DEFAULT_NAME).strip() or DEFAULT_NAME
            return self.async_create_entry(title=name, data=_clean(user_input))

        schema = vol.Schema(
            {vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector()}
        ).extend(_sensors_schema({}).schema)
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return WeatherUploaderOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_TYPE_SERVICE: ServiceSubentryFlow}


class WeatherUploaderOptionsFlow(OptionsFlow):
    """Change the station's sensors."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_clean(user_input))
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_options_schema(current))


SECRET_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)
COORD_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(min=-180, max=180, step="any", mode=selector.NumberSelectorMode.BOX)
)


def _interval_selector(service: str) -> selector.SelectSelector:
    minimum = SERVICE_MIN_INTERVAL.get(service, 1)
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[i for i in INTERVALS if int(i) >= minimum],
            mode=selector.SelectSelectorMode.DROPDOWN,
            translation_key="interval",
        )
    )


def _default_interval(service: str) -> str:
    return str(max(int(DEFAULT_INTERVAL), SERVICE_MIN_INTERVAL.get(service, 1)))


def _service_schema(
    service: str, current: dict[str, Any], hass: HomeAssistant, reconfigure: bool = False
) -> vol.Schema:
    def opt(key: str, default: Any) -> dict[str, Any]:
        return {"default": current.get(key, default)}

    fields: dict[Any, Any] = {}
    if service == SERVICE_IDOKEP:
        fields[vol.Required(CONF_ACCOUNT_TYPE, **opt(CONF_ACCOUNT_TYPE, ACCOUNT_NORMAL))] = (
            selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[ACCOUNT_NORMAL, ACCOUNT_PRO],
                    mode=selector.SelectSelectorMode.LIST,
                    translation_key="account_type",
                )
            )
        )
        fields[vol.Required(CONF_UPLOAD_FORMAT, **opt(CONF_UPLOAD_FORMAT, FORMAT_IDOKEP))] = (
            selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[FORMAT_IDOKEP, FORMAT_WU],
                    mode=selector.SelectSelectorMode.LIST,
                    translation_key="upload_format",
                )
            )
        )
    if service == SERVICE_OPENWEATHERMAP and not reconfigure:
        # The station is created (or found) through the API on submit
        fields[vol.Required(CONF_STATION_NAME, **opt(CONF_STATION_NAME, "HA_Weather_Station"))] = (
            selector.TextSelector()
        )
    else:
        fields[vol.Required(CONF_STATION_ID, **opt(CONF_STATION_ID, ""))] = selector.TextSelector()
    if service not in SERVICES_WITHOUT_KEY:
        fields[vol.Required(CONF_KEY, **opt(CONF_KEY, ""))] = SECRET_SELECTOR
    if service == SERVICE_CWOP:
        fields[vol.Required(CONF_LATITUDE, **opt(CONF_LATITUDE, hass.config.latitude))] = COORD_SELECTOR
        fields[vol.Required(CONF_LONGITUDE, **opt(CONF_LONGITUDE, hass.config.longitude))] = COORD_SELECTOR
    fields[vol.Required(CONF_INTERVAL, **opt(CONF_INTERVAL, _default_interval(service)))] = (
        _interval_selector(service)
    )
    if service not in FIXED_WIND_SERVICES:
        speed, gust = wind_modes(service, current)
        fields[vol.Optional(CONF_WIND)] = section(
            vol.Schema(
                {
                    vol.Required(CONF_WIND_SPEED_MODE, default=speed): _mode_selector(
                        SPEED_MODES, "wind_speed_mode"
                    ),
                    vol.Required(CONF_WIND_GUST_MODE, default=gust): _mode_selector(
                        GUST_MODES, "wind_gust_mode"
                    ),
                }
            ),
            {"collapsed": True},
        )
    return vol.Schema(fields)


def _mode_selector(options: tuple[str, ...], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(options), mode=selector.SelectSelectorMode.DROPDOWN, translation_key=key
        )
    )


def _flatten(user_input: dict[str, Any]) -> dict[str, Any]:
    """Store the wind section's fields next to the others."""
    data = dict(user_input)
    data.update(data.pop(CONF_WIND, None) or {})
    return data


def _make_step(service: str, reconfigure: bool):
    if reconfigure:
        async def step(self, user_input=None):
            return await self._async_reconfigure_form(service, user_input)
    else:
        async def step(self, user_input=None):
            return await self._async_service_form(service, user_input)
    return step


class ServiceSubentryFlow(ConfigSubentryFlow):
    """Add or change one upload service. Each service has its own step."""

    _service: str

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            self._service = user_input[CONF_SERVICE]
            return await self._async_service_form(self._service, None)
        schema = vol.Schema(
            {
                vol.Required(CONF_SERVICE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(SERVICES),
                        mode=selector.SelectSelectorMode.LIST,
                        translation_key="service",
                    )
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def _async_service_form(
        self, service: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_SERVICE: service, **_flatten(user_input)}
            if service == SERVICE_OPENWEATHERMAP:
                try:
                    data[CONF_STATION_ID] = await owm_station_id(
                        self.hass, data[CONF_KEY], str(data[CONF_STATION_NAME]).strip()
                    )
                except OwmError as err:
                    errors["base"] = err.reason
            if not errors:
                data[CONF_STATION_ID] = str(data[CONF_STATION_ID]).strip()
                unique_id = _unique_id(data)
                for sub in self._get_entry().subentries.values():
                    if _unique_id(dict(sub.data)) == unique_id:
                        return self.async_abort(reason="already_configured")
                return self.async_create_entry(
                    title=_title(data), data=data, unique_id=unique_id
                )
        return self.async_show_form(
            step_id=service,
            data_schema=self.add_suggested_values_to_schema(
                _service_schema(service, {}, self.hass), user_input or {}
            ),
            description_placeholders=_placeholders(service),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        service = self._get_reconfigure_subentry().data[CONF_SERVICE]
        return await self._async_reconfigure_form(service, None)

    async def _async_reconfigure_form(
        self, service: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            data = {**subentry.data, CONF_SERVICE: service, **_flatten(user_input)}
            data[CONF_STATION_ID] = str(data[CONF_STATION_ID]).strip()
            unique_id = _unique_id(data)
            for sub in self._get_entry().subentries.values():
                if sub.subentry_id != subentry.subentry_id and _unique_id(dict(sub.data)) == unique_id:
                    return self.async_abort(reason="already_configured")
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                data=data,
                title=_title(data),
                unique_id=_unique_id(data),
            )
        return self.async_show_form(
            step_id=f"reconfigure_{service}",
            data_schema=_service_schema(service, dict(subentry.data), self.hass, True),
            description_placeholders=_placeholders(service),
        )


for _svc in SERVICES:
    setattr(ServiceSubentryFlow, f"async_step_{_svc}", _make_step(_svc, False))
    setattr(ServiceSubentryFlow, f"async_step_reconfigure_{_svc}", _make_step(_svc, True))


class OwmError(Exception):
    """OpenWeatherMap station lookup or creation failed."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


async def owm_station_id(hass: HomeAssistant, api_key: str, name: str) -> str:
    """Return the internal ID of the OWM station called `name`, creating it if needed."""
    session = async_get_clientsession(hass)
    timeout = aiohttp.ClientTimeout(total=30)
    try:
        async with session.get(URL_OWM_STATIONS, params={"appid": api_key}, timeout=timeout) as resp:
            if resp.status == 401:
                raise OwmError("invalid_auth")
            if resp.status != 200:
                raise OwmError("cannot_connect")
            stations = await resp.json(content_type=None)
        for station in stations if isinstance(stations, list) else []:
            if isinstance(station, dict) and station.get("external_id") == name:
                if internal := station.get("id") or station.get("ID"):
                    return str(internal)
        body = {
            "external_id": name,
            "name": name,
            "latitude": round(hass.config.latitude, 5),
            "longitude": round(hass.config.longitude, 5),
            "altitude": round(hass.config.elevation or 0),
        }
        async with session.post(
            URL_OWM_STATIONS, params={"appid": api_key}, json=body, timeout=timeout
        ) as resp:
            if resp.status == 401:
                raise OwmError("invalid_auth")
            if resp.status != 201:
                raise OwmError("cannot_create")
            created = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise OwmError("cannot_connect") from err
    if not (internal := created.get("ID") or created.get("id")):
        raise OwmError("cannot_create")
    return str(internal)


def _is_idokep_pro(data: dict[str, Any]) -> bool:
    return data[CONF_SERVICE] == SERVICE_IDOKEP and data.get(CONF_ACCOUNT_TYPE) == ACCOUNT_PRO


def _unique_id(data: dict[str, Any]) -> str:
    """One upload per site and account. Időkép Normal and Pro are separate
    accounts, even with the same user name."""
    service = data[CONF_SERVICE]
    if service == SERVICE_IDOKEP:
        service = f"{service}_{data.get(CONF_ACCOUNT_TYPE) or ACCOUNT_NORMAL}"
    return f"{service}_{str(data[CONF_STATION_ID]).strip().lower()}"


def _title(data: dict[str, Any]) -> str:
    label = data.get(CONF_STATION_NAME) or data[CONF_STATION_ID]
    name = SERVICE_NAMES[data[CONF_SERVICE]]
    if _is_idokep_pro(data):
        name = f"{name} Pro"
    return f"{name} ({label})"


def _placeholders(service: str) -> dict[str, str]:
    site = SERVICE_SITES[service]
    return {
        "service": SERVICE_NAMES[service],
        "logo": f'<img src="{SERVICE_LOGOS[service]}" alt="{SERVICE_NAMES[service]}" width="64" height="64">',
        "site": site,
        "domain": site.removeprefix("https://").removeprefix("http://").removeprefix("www."),
        "help_url": SERVICE_HELP_URLS.get(service, site),
    }
