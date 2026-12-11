"""Constants for Weather Station Uploader."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "weather_station_uploader"
VERSION: Final = "0.4.0"

SUBENTRY_TYPE_SERVICE: Final = "service"

# Station options: data quality
CONF_MAX_AGE: Final = "max_sensor_age"  # minutes, 0 = off
CONF_QUALITY_CHECKS: Final = "quality_checks"
DEFAULT_MAX_AGE: Final = 120
OPTION_KEYS: Final = (CONF_MAX_AGE, CONF_QUALITY_CHECKS)

# Station sensors (config entry data / options)
CONF_TEMPERATURE: Final = "temperature"
CONF_HUMIDITY: Final = "humidity"
CONF_PRESSURE: Final = "pressure"
CONF_PRESSURE_ABSOLUTE: Final = "pressure_absolute"
CONF_INDOOR_TEMPERATURE: Final = "indoor_temperature"
CONF_WIND_DIRECTION: Final = "wind_direction"
CONF_WIND_SPEED: Final = "wind_speed"
CONF_WIND_GUST: Final = "wind_gust"
CONF_RAIN_1H: Final = "rain_1h"
CONF_RAIN_RATE: Final = "rain_rate"
CONF_RAIN_24H: Final = "rain_24h"
CONF_RAIN_DAILY: Final = "rain_daily"
CONF_RAIN_TOTAL: Final = "rain_total"
CONF_SOLAR_RADIATION: Final = "solar_radiation"
CONF_UV_INDEX: Final = "uv_index"

SENSOR_KEYS: Final = (
    CONF_TEMPERATURE,
    CONF_HUMIDITY,
    CONF_PRESSURE,
    CONF_PRESSURE_ABSOLUTE,
    CONF_INDOOR_TEMPERATURE,
    CONF_WIND_DIRECTION,
    CONF_WIND_SPEED,
    CONF_WIND_GUST,
    CONF_RAIN_1H,
    CONF_RAIN_RATE,
    CONF_RAIN_24H,
    CONF_RAIN_DAILY,
    CONF_RAIN_TOTAL,
    CONF_SOLAR_RADIATION,
    CONF_UV_INDEX,
)

# Service subentry data
CONF_SERVICE: Final = "service"
CONF_STATION_ID: Final = "station_id"
CONF_KEY: Final = "key"
CONF_INTERVAL: Final = "interval"
CONF_ACCOUNT_TYPE: Final = "account_type"
CONF_UPLOAD_FORMAT: Final = "upload_format"
CONF_LATITUDE: Final = "latitude"
CONF_LONGITUDE: Final = "longitude"
CONF_STATION_NAME: Final = "station_name"

SERVICE_IDOKEP: Final = "idokep"
SERVICE_METNET: Final = "metnet"
SERVICE_METESZ: Final = "metesz"
SERVICE_WUNDERGROUND: Final = "wunderground"
SERVICE_WINDY: Final = "windy"
SERVICE_WOWBE: Final = "wowbe"
SERVICE_PWSWEATHER: Final = "pwsweather"
SERVICE_WEATHERCLOUD: Final = "weathercloud"
SERVICE_OPENWEATHERMAP: Final = "openweathermap"
SERVICE_CWOP: Final = "cwop"
SERVICE_AWEKAS: Final = "awekas"
SERVICE_WINDGURU: Final = "windguru"
SERVICES: Final = (
    SERVICE_IDOKEP,
    SERVICE_METNET,
    SERVICE_METESZ,
    SERVICE_WUNDERGROUND,
    SERVICE_AWEKAS,
    SERVICE_WINDY,
    SERVICE_WINDGURU,
    SERVICE_WOWBE,
    SERVICE_PWSWEATHER,
    SERVICE_WEATHERCLOUD,
    SERVICE_OPENWEATHERMAP,
    SERVICE_CWOP,
)

SERVICE_NAMES: Final = {
    SERVICE_IDOKEP: "Időkép",
    SERVICE_METNET: "Metnet",
    SERVICE_METESZ: "MET-ÉSZ",
    SERVICE_WUNDERGROUND: "Weather Underground",
    SERVICE_WINDY: "Windy",
    SERVICE_WOWBE: "WOW-BE",
    SERVICE_PWSWEATHER: "PWSWeather",
    SERVICE_WEATHERCLOUD: "Weathercloud",
    SERVICE_OPENWEATHERMAP: "OpenWeatherMap",
    SERVICE_CWOP: "CWOP",
    SERVICE_AWEKAS: "AWEKAS",
    SERVICE_WINDGURU: "Windguru",
}

SERVICE_SITES: Final = {
    SERVICE_IDOKEP: "https://www.idokep.hu",
    SERVICE_METNET: "https://www.metnet.hu",
    SERVICE_METESZ: "https://metesz.met.hu",
    SERVICE_WUNDERGROUND: "https://www.wunderground.com",
    SERVICE_WINDY: "https://stations.windy.com",
    SERVICE_WOWBE: "https://wow.meteo.be",
    SERVICE_PWSWEATHER: "https://www.pwsweather.com",
    SERVICE_WEATHERCLOUD: "https://weathercloud.net",
    SERVICE_OPENWEATHERMAP: "https://openweathermap.org",
    SERVICE_CWOP: "http://www.wxqa.com",
    SERVICE_AWEKAS: "https://www.awekas.at",
    SERVICE_WINDGURU: "https://stations.windguru.cz",
}

# Logos are loaded straight from each service's own site
SERVICE_LOGOS: Final = {
    SERVICE_IDOKEP: "https://www.idokep.hu/apple-touch-icon-180x180.png",
    SERVICE_METNET: "https://www.metnet.hu/apple-touch-icon.png",
    SERVICE_METESZ: "https://www.met.hu/apple-touch-icon.png",
    SERVICE_WUNDERGROUND: "https://www.wunderground.com/wu-static/images/pwa/WU-PWA-icon-192x192.png",
    SERVICE_WINDY: "https://img.windy.com/albums/icons/icon512x512.png",
    SERVICE_WOWBE: "https://wow.meteo.be/wp-content/themes/wowbe/assets/img/favicon-180x180.png",
    SERVICE_PWSWEATHER: "https://www.pwsweather.com/icons/icon-192x192.png",
    SERVICE_WEATHERCLOUD: "https://weathercloud.net/images/logos/apple-touch-icon.png",
    SERVICE_OPENWEATHERMAP: "https://openweathermap.org/icon.svg",
    SERVICE_CWOP: "https://www.google.com/s2/favicons?domain=wxqa.com&sz=128",
    SERVICE_AWEKAS: "https://www.google.com/s2/favicons?domain=awekas.at&sz=128",
    SERVICE_WINDGURU: "https://www.google.com/s2/favicons?domain=windguru.cz&sz=128",
}

# Fastest upload each service allows, in minutes (documented limits)
SERVICE_MIN_INTERVAL: Final = {
    SERVICE_WINDY: 5,
    SERVICE_PWSWEATHER: 5,
    SERVICE_CWOP: 5,
    SERVICE_WEATHERCLOUD: 10,
}

# Services that need no password
SERVICES_WITHOUT_KEY: Final = (SERVICE_CWOP,)

ACCOUNT_NORMAL: Final = "normal"
ACCOUNT_PRO: Final = "pro"
FORMAT_IDOKEP: Final = "idokep"
FORMAT_WU: Final = "wu"

INTERVALS: Final = ("1", "2", "5", "10", "15")
DEFAULT_INTERVAL: Final = "5"

# Consecutive failures before a repair issue is raised
FAILURES_BEFORE_ISSUE: Final = 10
REQUEST_TIMEOUT: Final = 15

# Help links shown in the service forms (hassfest wants URLs as placeholders)
SERVICE_HELP_URLS: Final = {
    "idokep": "https://www.idokep.hu/regisztracio?szint=halado",
    "metesz": "https://docs.google.com/document/d/1tJW0m9SudvlGxoeCq2PnnRyquk1i1p9iz93StwaQMNY",
    "wunderground": "https://www.wunderground.com/member/devices",
    "windy": "https://stations.windy.com",
    "wowbe": "https://wow.meteo.be",
    "pwsweather": "https://dashboard.pwsweather.com",
    "weathercloud": "https://weathercloud.net",
    "openweathermap": "https://home.openweathermap.org/api_keys",
    "awekas": "https://www.awekas.at/main/en/join/",
    "windguru": "https://stations.windguru.cz",
}


# ---- How each service gets the wind ----------------------------------------
CONF_WIND: Final = "wind"  # form section
CONF_WIND_SPEED_MODE: Final = "wind_speed_mode"
CONF_WIND_GUST_MODE: Final = "wind_gust_mode"

SPEED_CURRENT: Final = "current"
SPEED_AVG_1M: Final = "avg_1m"
SPEED_AVG_2M: Final = "avg_2m"
SPEED_AVG_10M: Final = "avg_10m"
SPEED_AVG_INTERVAL: Final = "avg_interval"
SPEED_MODES: Final = (SPEED_CURRENT, SPEED_AVG_1M, SPEED_AVG_2M, SPEED_AVG_10M, SPEED_AVG_INTERVAL)

GUST_SINCE_UPLOAD: Final = "since_upload"
GUST_MAX_5M: Final = "max_5m"
GUST_MAX_10M: Final = "max_10m"
GUST_MODES: Final = (GUST_SINCE_UPLOAD, GUST_MAX_5M, GUST_MAX_10M)

# Defaults follow what each site expects; CWOP is fixed by the APRS format
DEFAULT_WIND_MODES: Final = {
    SERVICE_IDOKEP: (SPEED_AVG_10M, GUST_MAX_10M),
    SERVICE_METESZ: (SPEED_AVG_10M, GUST_MAX_10M),
    SERVICE_WINDGURU: (SPEED_AVG_INTERVAL, GUST_SINCE_UPLOAD),
    SERVICE_CWOP: (SPEED_AVG_1M, GUST_MAX_5M),
}
FIXED_WIND_SERVICES: Final = (SERVICE_CWOP,)


def wind_modes(service: str, data: dict) -> tuple[str, str]:
    """(speed mode, gust mode) of a service: its setting, or the site's default."""
    speed, gust = DEFAULT_WIND_MODES.get(service, (SPEED_CURRENT, GUST_SINCE_UPLOAD))
    if service in FIXED_WIND_SERVICES:
        return speed, gust
    return data.get(CONF_WIND_SPEED_MODE) or speed, data.get(CONF_WIND_GUST_MODE) or gust
