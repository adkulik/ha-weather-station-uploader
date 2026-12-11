"""Build the upload request of each service. Pure functions, no I/O.

Protocol details of Windy, WOW-BE, PWSWeather, Weathercloud,
OpenWeatherMap and CWOP follow lancer73/ha-weather-uploader
(MIT License, Copyright (c) 2026 Roel Gloudemans), which verified them
against each service's documentation.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlencode

from homeassistant.const import UnitOfLength, UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.util.unit_conversion import (
    DistanceConverter,
    PressureConverter,
    SpeedConverter,
    TemperatureConverter,
)

from .const import (
    ACCOUNT_PRO,
    CONF_ACCOUNT_TYPE,
    CONF_INTERVAL,
    CONF_KEY,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_SERVICE,
    CONF_STATION_ID,
    CONF_UPLOAD_FORMAT,
    FORMAT_WU,
    SERVICE_AWEKAS,
    SERVICE_CWOP,
    SERVICE_IDOKEP,
    SERVICE_METESZ,
    SERVICE_METNET,
    SERVICE_OPENWEATHERMAP,
    SERVICE_PWSWEATHER,
    SERVICE_WEATHERCLOUD,
    SERVICE_WINDGURU,
    SERVICE_WINDY,
    SERVICE_WOWBE,
    SERVICE_WUNDERGROUND,
    VERSION,
)
from .measurement import Measurement

USER_AGENT = f"HA-Weather-Station-Uploader/{VERSION}"
IDOKEP_USER_AGENT = "IdokepAutomata/500 (Windows)"
SOFTWARE_TYPE = "HA_Uploader"

URL_IDOKEP = "https://automata.idokep.hu/sendws.php"
URL_IDOKEP_PRO = "https://pro.idokep.hu/sendws.php"
URL_IDOKEP_WU = "https://automata.idokep.hu/weatherstation/updateweatherstation.php"
URL_METNET = "https://www.metnet.hu/api/wu/updateweatherstation.php"
URL_METESZ = "https://metesz.met.hu/pws"
URL_WUNDERGROUND = "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php"
URL_WINDY = "https://stations.windy.com/api/v2/observation/update"
URL_WOWBE = "https://wow.meteo.be/api/v2/send/weatherunderground"
URL_PWSWEATHER = "https://pwsupdate.pwsweather.com/api/v1/submitwx"
URL_WEATHERCLOUD = "https://api.weathercloud.net/v01/set"
URL_OWM_MEASUREMENTS = "https://api.openweathermap.org/data/3.0/measurements"
URL_OWM_STATIONS = "https://api.openweathermap.org/data/3.0/stations"
# AWEKAS takes the WU protocol ("WU Fastlink")
URL_AWEKAS = "https://ws.awekas.at/weatherstation/updateweatherstation.php"
# Windguru upload API; the password never leaves HA, only an MD5 hash of it
URL_WINDGURU = "https://www.windguru.cz/upload/api.php"

CWOP_HOST = "cwop.aprs.net"
CWOP_PORT = 14580

# How success is decided
Check = Literal["http", "wu_success", "body_200", "status_204", "no_error"]


@dataclass(slots=True)
class UploadRequest:
    """A ready-to-send HTTP request."""

    base_url: str
    query: str = ""
    user_agent: str = USER_AGENT
    method: Literal["GET", "POST"] = "GET"
    json: Any = None
    check: Check = "http"

    @property
    def url(self) -> str:
        return f"{self.base_url}?{self.query}" if self.query else self.base_url


@dataclass(slots=True)
class CwopPacket:
    """An APRS-IS login line and weather packet for CWOP."""

    login: str
    packet: str
    host: str = CWOP_HOST
    port: int = CWOP_PORT
    redacted: str = field(default="")


# ---- unit helpers --------------------------------------------------------
def _f(c: float) -> float:
    return TemperatureConverter.convert(c, UnitOfTemperature.CELSIUS, UnitOfTemperature.FAHRENHEIT)


def _mph(ms: float) -> float:
    return SpeedConverter.convert(ms, UnitOfSpeed.METERS_PER_SECOND, UnitOfSpeed.MILES_PER_HOUR)


def _inch(mm: float) -> float:
    return DistanceConverter.convert(mm, UnitOfLength.MILLIMETERS, UnitOfLength.INCHES)


def _knots(ms: float) -> float:
    return SpeedConverter.convert(ms, UnitOfSpeed.METERS_PER_SECOND, UnitOfSpeed.KNOTS)


def _inhg(hpa: float) -> float:
    return PressureConverter.convert(hpa, UnitOfPressure.HPA, UnitOfPressure.INHG)


def _hu(value: float) -> str:
    """Időkép number format: two decimals, decimal comma."""
    return f"{value:.2f}".replace(".", ",")


def _put(params: list[tuple[str, str]], key: str, value: float | None, fmt: str) -> None:
    if value is not None:
        params.append((key, format(value, fmt)))


# ---- Weather Underground protocol -----------------------------------------
def wu_params(m: Measurement) -> list[tuple[str, str]]:
    """Weather Underground protocol fields (imperial units)."""
    p: list[tuple[str, str]] = []
    _put(p, "tempf", None if m.temperature is None else _f(m.temperature), ".1f")
    _put(p, "indoortempf", None if m.indoor_temperature is None else _f(m.indoor_temperature), ".1f")
    if m.humidity is not None:
        p.append(("humidity", str(int(round(m.humidity)))))
        if (dp := m.dew_point) is not None:
            p.append(("dewptf", f"{_f(dp):.1f}"))
    _put(p, "baromin", None if m.pressure is None else _inhg(m.pressure), ".3f")
    if m.wind_direction is not None:
        p.append(("winddir", str(int(round(m.wind_direction)) % 360)))
    _put(p, "windspeedmph", None if m.wind_speed is None else _mph(m.wind_speed), ".1f")
    _put(p, "windgustmph", None if m.wind_gust is None else _mph(m.wind_gust), ".1f")
    _put(p, "windgustmph_10m", None if m.wind_gust_10m is None else _mph(m.wind_gust_10m), ".1f")
    _put(p, "rainin", None if m.rain_1h is None else _inch(m.rain_1h), ".3f")
    _put(p, "dailyrainin", None if m.rain_daily is None else _inch(m.rain_daily), ".3f")
    _put(p, "solarradiation", m.solar_radiation, ".1f")
    _put(p, "UV", m.uv_index, ".1f")
    p.append(("softwaretype", SOFTWARE_TYPE))
    p.append(("action", "updateraw"))
    return p


def idokep_params(m: Measurement, user: str, password: str, now_local: datetime) -> list[tuple[str, str]]:
    """Időkép's own sendws.php fields (metric units), the same for Normal and Pro."""
    p: list[tuple[str, str]] = [
        ("user", user),
        ("pass", password),
        ("ev", str(now_local.year)),
        ("ho", str(now_local.month)),
        ("nap", str(now_local.day)),
        ("ora", str(now_local.hour)),
        ("perc", str(now_local.minute)),
        ("mp", str(now_local.second)),
    ]
    for key, value in (
        ("hom", m.temperature),
        ("rh", m.humidity),
        ("p", m.pressure),
        ("inhom", m.indoor_temperature),
        ("csap", m.rain_24h),
        ("csapdaily", m.rain_daily),
        ("csap1h", m.rain_1h),
        ("csaptotal", m.rain_total),
        ("szelirany", m.wind_direction),
        ("szelero", m.wind_speed),
        ("szellokes", m.wind_gust),
    ):
        if value is not None:
            p.append((key, _hu(value)))
    if m.solar_radiation is not None:
        p.append(("napfeny", str(int(round(m.solar_radiation)))))
    if m.uv_index is not None:
        p.append(("uv", _hu(m.uv_index)))
    p.append(("tipus", SOFTWARE_TYPE))
    return p


# ---- other networks -------------------------------------------------------
def windy_params(m: Measurement) -> list[tuple[str, str]]:
    """Windy v2 observation fields (metric). Prefers station pressure."""
    p: list[tuple[str, str]] = []
    _put(p, "temp", m.temperature, ".1f")
    _put(p, "dewpoint", m.dew_point, ".1f")
    _put(p, "humidity", m.humidity, ".0f")
    pressure = m.pressure_absolute if m.pressure_absolute is not None else m.pressure
    _put(p, "mbar", pressure, ".1f")
    _put(p, "wind", m.wind_speed, ".1f")
    _put(p, "gust", m.wind_gust, ".1f")
    if m.wind_direction is not None:
        p.append(("winddir", str(int(round(m.wind_direction)) % 360)))
    _put(p, "precip", m.rain_1h, ".1f")
    _put(p, "uv", m.uv_index, ".1f")
    _put(p, "solarradiation", m.solar_radiation, ".0f")
    return p


def wowbe_body(m: Measurement, station: str, key: str, now_utc: datetime) -> dict[str, Any]:
    """WOW-BE JSON body (WU field names, imperial units)."""
    body: dict[str, Any] = {
        "ID": station,
        "PASSWORD": key,
        "dateutc": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
        "action": "updateraw",
        "softwaretype": SOFTWARE_TYPE,
    }

    def put(k: str, v: float | None, digits: int) -> None:
        if v is not None:
            body[k] = round(v, digits)

    put("tempf", None if m.temperature is None else _f(m.temperature), 1)
    put("dewptf", None if m.dew_point is None else _f(m.dew_point), 1)
    put("humidity", m.humidity, 0)
    put("windspeedmph", None if m.wind_speed is None else _mph(m.wind_speed), 1)
    put("windgustmph", None if m.wind_gust is None else _mph(m.wind_gust), 1)
    put("winddir", m.wind_direction, 0)
    # rainin is a rate (in/h) on WOW-BE, not an hourly sum
    put("rainin", None if m.rain_rate is None else _inch(m.rain_rate), 3)
    put("dailyrainin", None if m.rain_daily is None else _inch(m.rain_daily), 3)
    put("solarradiation", m.solar_radiation, 1)
    put("UV", m.uv_index, 1)
    # Relative pressure wins on the server; send only one of the two
    if m.pressure is not None:
        put("baromin", _inhg(m.pressure), 3)
    else:
        put("absbaromin", None if m.pressure_absolute is None else _inhg(m.pressure_absolute), 3)
    return body


def pwsweather_params(m: Measurement, now_utc: datetime) -> list[tuple[str, str]]:
    """PWSWeather: WU protocol with a real UTC timestamp."""
    params = [("dateutc", now_utc.strftime("%Y-%m-%d %H:%M:%S"))]
    return params + wu_params(m)


def weathercloud_params(m: Measurement) -> list[tuple[str, str]]:
    """Weathercloud: metric values as integers scaled by 10."""
    p: list[tuple[str, str]] = []

    def put(k: str, v: float | None, factor: int) -> None:
        if v is not None:
            p.append((k, str(round(v * factor))))

    put("temp", m.temperature, 10)
    put("tempin", m.indoor_temperature, 10)
    put("dew", m.dew_point, 10)
    put("hum", m.humidity, 1)
    put("bar", m.pressure, 10)
    put("wspd", m.wind_speed, 10)
    put("wspdhi", m.wind_gust, 10)
    put("wdir", None if m.wind_direction is None else m.wind_direction % 360, 1)
    put("rain", m.rain_daily, 10)
    put("rainrate", m.rain_rate, 10)
    put("solarrad", m.solar_radiation, 10)
    put("uvi", m.uv_index, 10)
    return p


def owm_measurement(m: Measurement, station_id: str, now_utc: datetime) -> dict[str, Any]:
    """OpenWeatherMap station measurement (metric)."""
    body: dict[str, Any] = {"station_id": station_id, "dt": int(now_utc.timestamp())}
    for key, value in (
        ("temperature", m.temperature),
        ("dew_point", m.dew_point),
        ("humidity", m.humidity),
        ("pressure", m.pressure),
        ("wind_speed", m.wind_speed),
        ("wind_gust", m.wind_gust),
        ("wind_deg", m.wind_direction),
        ("rain_1h", m.rain_1h),
        ("rain_24h", m.rain_24h),
    ):
        if value is not None:
            body[key] = round(value, 2)
    return body


# ---- Windguru -------------------------------------------------------------
def windguru_params(
    m: Measurement, uid: str, password: str, interval_min: int, now_utc: datetime
) -> list[tuple[str, str]]:
    """Windguru upload API: knots, °C, hPa; auth = md5(salt + uid + password)."""
    salt = str(int(now_utc.timestamp() * 1000))
    digest = hashlib.md5(f"{salt}{uid}{password}".encode()).hexdigest()  # noqa: S324 - required by the API
    p: list[tuple[str, str]] = [
        ("uid", uid),
        ("salt", salt),
        ("hash", digest),
        ("interval", str(interval_min * 60)),
    ]
    _put(p, "wind_avg", None if m.wind_speed is None else _knots(m.wind_speed), ".1f")
    _put(p, "wind_max", None if m.wind_gust is None else _knots(m.wind_gust), ".1f")
    if m.wind_direction is not None:
        p.append(("wind_direction", str(int(round(m.wind_direction)) % 360)))
    _put(p, "temperature", m.temperature, ".1f")
    _put(p, "rh", m.humidity, ".0f")
    _put(p, "mslp", m.pressure, ".1f")
    return p


# ---- CWOP (APRS-IS) -------------------------------------------------------
def _lat(value: float) -> str:
    hemi = "N" if value >= 0 else "S"
    value = abs(value)
    deg = int(value)
    return f"{deg:02d}{(value - deg) * 60:05.2f}{hemi}"


def _lon(value: float) -> str:
    hemi = "E" if value >= 0 else "W"
    value = abs(value)
    deg = int(value)
    return f"{deg:03d}{(value - deg) * 60:05.2f}{hemi}"


def _fixed(value: float | None, width: int, scale: float = 1.0) -> str:
    if value is None:
        return "." * width
    scaled = max(0, min(round(value * scale), 10**width - 1))
    return f"{scaled:0{width}d}"


def cwop_packet(
    m: Measurement, callsign: str, latitude: float, longitude: float, now_utc: datetime
) -> CwopPacket:
    """APRS weather packet. Wind dir, speed, gust and temp are mandatory, in order."""
    if m.temperature is None:
        temp = "..."
    else:
        tf = round(_f(m.temperature))
        temp = f"-{min(abs(tf), 99):02d}" if tf < 0 else f"{min(tf, 999):03d}"
    position = f"{_lat(latitude)}/{_lon(longitude)}"
    # APRS gust: the peak of the last 5 minutes
    gust = m.wind_gust_5m if m.wind_gust_5m is not None else m.wind_gust
    body = (
        f"_{_fixed(m.wind_direction, 3)}"
        f"/{_fixed(None if m.wind_speed is None else _mph(m.wind_speed), 3)}"
        f"g{_fixed(None if gust is None else _mph(gust), 3)}"
        f"t{temp}"
    )
    if m.rain_1h is not None:
        body += f"r{_fixed(_inch(m.rain_1h), 3, 100)}"
    if m.rain_24h is not None:
        body += f"p{_fixed(_inch(m.rain_24h), 3, 100)}"
    if m.rain_daily is not None:
        body += f"P{_fixed(_inch(m.rain_daily), 3, 100)}"
    if m.humidity is not None:
        rh = round(m.humidity)
        body += f"h{0 if rh >= 100 else max(1, rh):02d}"
    if m.pressure is not None:
        body += f"b{_fixed(m.pressure, 5, 10)}"
    if m.solar_radiation is not None:
        w = round(m.solar_radiation)
        body += f"L{w:03d}" if w < 1000 else f"l{min(w - 1000, 999):03d}"
    head = f"{callsign}>APRS,TCPIP*:@{now_utc.strftime('%d%H%M')}z"
    return CwopPacket(
        login=f"user {callsign} pass -1 vers HA-Weather-Station-Uploader {VERSION}",
        packet=f"{head}{position}{body}",
        redacted=f"{head}<position>{body}",
    )


# ---- dispatcher -----------------------------------------------------------
def build_request(
    service_data: dict, m: Measurement, now_local: datetime, now_utc: datetime
) -> UploadRequest | CwopPacket:
    """Build the request for one service subentry."""
    service = service_data[CONF_SERVICE]
    station = str(service_data.get(CONF_STATION_ID, "")).strip()
    key = str(service_data.get(CONF_KEY, ""))
    head = [("ID", station), ("PASSWORD", key)]

    if service == SERVICE_IDOKEP:
        pro = service_data.get(CONF_ACCOUNT_TYPE) == ACCOUNT_PRO
        if not pro and service_data.get(CONF_UPLOAD_FORMAT) == FORMAT_WU:
            params = [*head, ("dateutc", "now"), *wu_params(m)]
            return UploadRequest(URL_IDOKEP_WU, urlencode(params), IDOKEP_USER_AGENT)
        params = idokep_params(m, station, key, now_local)
        return UploadRequest(
            URL_IDOKEP_PRO if pro else URL_IDOKEP, urlencode(params, safe=","), IDOKEP_USER_AGENT
        )
    if service == SERVICE_METESZ:
        dateutc = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        return UploadRequest(URL_METESZ, urlencode([*head, ("dateutc", dateutc), *wu_params(m)]))
    if service == SERVICE_METNET:
        return UploadRequest(URL_METNET, urlencode([*head, ("dateutc", "now"), *wu_params(m)]))
    if service == SERVICE_WUNDERGROUND:
        return UploadRequest(
            URL_WUNDERGROUND,
            urlencode([*head, ("dateutc", "now"), *wu_params(m)]),
            check="wu_success",
        )
    if service == SERVICE_WINDY:
        params = [("station", station), ("PASSWORD", key), *windy_params(m)]
        return UploadRequest(URL_WINDY, urlencode(params))
    if service == SERVICE_WOWBE:
        return UploadRequest(URL_WOWBE, method="POST", json=wowbe_body(m, station, key, now_utc))
    if service == SERVICE_PWSWEATHER:
        return UploadRequest(URL_PWSWEATHER, urlencode([*head, *pwsweather_params(m, now_utc)]))
    if service == SERVICE_WEATHERCLOUD:
        params = [("wid", station), ("key", key), *weathercloud_params(m)]
        return UploadRequest(URL_WEATHERCLOUD, urlencode(params), check="body_200")
    if service == SERVICE_OPENWEATHERMAP:
        return UploadRequest(
            URL_OWM_MEASUREMENTS,
            urlencode([("appid", key)]),
            method="POST",
            json=[owm_measurement(m, station, now_utc)],
            check="status_204",
        )
    if service == SERVICE_AWEKAS:
        return UploadRequest(
            URL_AWEKAS, urlencode([*head, ("dateutc", "now"), *wu_params(m)]), check="no_error"
        )
    if service == SERVICE_WINDGURU:
        interval = int(service_data.get(CONF_INTERVAL, 5))
        params = windguru_params(m, station, key, interval, now_utc)
        return UploadRequest(URL_WINDGURU, urlencode(params), check="no_error")
    if service == SERVICE_CWOP:
        return cwop_packet(
            m,
            station.upper(),
            float(service_data[CONF_LATITUDE]),
            float(service_data[CONF_LONGITUDE]),
            now_utc,
        )
    raise ValueError(f"Unknown service {service}")
