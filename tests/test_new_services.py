"""Tests for the services adopted from lancer73/ha-weather-uploader."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qsl, urlsplit

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.weather_station_uploader.const import DOMAIN
from custom_components.weather_station_uploader.measurement import Measurement
from custom_components.weather_station_uploader.protocols import (
    URL_OWM_STATIONS,
    CwopPacket,
    build_request,
    cwop_packet,
)

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
NOW = datetime(2026, 11, 27, 19, 5, 7, tzinfo=dt_util.UTC)
M = Measurement(
    temperature=-3.2, humidity=100, pressure=1016.4, pressure_absolute=1001.0,
    wind_direction=337.5, wind_speed=5.0, wind_gust=7.5, rain_1h=1.2, rain_24h=5.0,
    rain_daily=2.4, rain_rate=0.6, solar_radiation=1050, uv_index=1.4,
)


def q(req):
    return dict(parse_qsl(urlsplit(req.url).query))


def test_windy():
    r = build_request({"service": "windy", "station_id": "abc", "key": "pw"}, M, NOW, NOW)
    p = q(r)
    assert r.base_url == "https://stations.windy.com/api/v2/observation/update"
    assert p["station"] == "abc" and p["PASSWORD"] == "pw"
    assert p["temp"] == "-3.2" and p["mbar"] == "1001.0" and p["wind"] == "5.0"
    assert p["winddir"] == "338" and p["precip"] == "1.2"


def test_wowbe():
    r = build_request({"service": "wowbe", "station_id": "S1", "key": "k"}, M, NOW, NOW)
    assert r.method == "POST" and r.json["dateutc"] == "2026-11-27 19:05:07"
    assert r.json["ID"] == "S1" and r.json["PASSWORD"] == "k"
    assert r.json["baromin"] == 30.014 and "absbaromin" not in r.json
    assert r.json["rainin"] == round(0.6 / 25.4, 3)


def test_pwsweather_and_weathercloud():
    p = q(build_request({"service": "pwsweather", "station_id": "P", "key": "k"}, M, NOW, NOW))
    assert p["dateutc"] == "2026-11-27 19:05:07" and p["tempf"] == "26.2"
    r = build_request({"service": "weathercloud", "station_id": "w", "key": "k"}, M, NOW, NOW)
    p = q(r)
    assert r.check == "body_200"
    assert p["temp"] == "-32" and p["bar"] == "10164" and p["wspd"] == "50"
    assert p["rainrate"] == "6" and p["wdir"] == "338" and p["hum"] == "100"


def test_owm_request():
    r = build_request({"service": "openweathermap", "station_id": "5f0", "key": "api"}, M, NOW, NOW)
    assert r.method == "POST" and r.check == "status_204" and q(r) == {"appid": "api"}
    assert r.json[0]["station_id"] == "5f0" and r.json[0]["pressure"] == 1016.4


def test_cwop_packet():
    pkt = cwop_packet(M, "FW1234", 47.7334, 19.6831, NOW)
    assert pkt.packet == (
        "FW1234>APRS,TCPIP*:@271905z4744.00N/01940.99E"
        "_338/011g017t026r005p020P009h00b10164l050"
    )
    assert "<position>" in pkt.redacted and "4744" not in pkt.redacted
    assert pkt.login.startswith("user FW1234 pass -1 vers ")


async def _entry(hass):
    hass.states.async_set("sensor.t", "1.0", {"unit_of_measurement": "°C"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "X", "temperature": "sensor.t"})
    await hass.async_block_till_done()
    return r["result"]


async def test_owm_flow_creates_station(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _entry(hass)
    aioclient_mock.get(URL_OWM_STATIONS, json=[{"external_id": "other", "id": "1"}])
    aioclient_mock.post(URL_OWM_STATIONS, status=201, json={"ID": "abc123"})
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": "openweathermap"})
    assert r["step_id"] == "openweathermap"
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"station_name": "Home", "key": "api", "interval": "5"}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    sub = next(iter(entry.subentries.values()))
    assert sub.data["station_id"] == "abc123" and sub.title == "OpenWeatherMap (Home)"


async def test_owm_flow_bad_key(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _entry(hass)
    aioclient_mock.get(URL_OWM_STATIONS, status=401)
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": "openweathermap"})
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"station_name": "Home", "key": "bad", "interval": "5"}
    )
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "invalid_auth"}


async def test_cwop_flow_and_send(hass: HomeAssistant) -> None:
    hass.config.latitude, hass.config.longitude = 47.7, 19.6
    entry = await _entry(hass)
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": "cwop"})
    assert r["step_id"] == "cwop"
    names = [str(k) for k in r["data_schema"].schema]
    assert "key" not in names and "latitude" in names
    assert [o for o in r["data_schema"].schema[next(k for k in r["data_schema"].schema if str(k) == "interval")].config["options"]] == ["5", "10", "15"]
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"station_id": "fw1234", "latitude": 47.7, "longitude": 19.6, "interval": "5"}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    service = next(iter(entry.runtime_data.services.values()))
    reader = MagicMock(readline=AsyncMock(side_effect=[b"# banner\r\n", b"# logresp FW1234 unverified\r\n"]))
    writer = MagicMock(drain=AsyncMock(), wait_closed=AsyncMock())
    with patch("asyncio.open_connection", AsyncMock(return_value=(reader, writer))):
        await service.async_upload()
    assert service.status == "ok", service.last_error
    sent = b"".join(c.args[0] for c in writer.write.call_args_list).decode()
    assert "user FW1234 pass -1" in sent and "FW1234>APRS,TCPIP*:@" in sent
    assert isinstance(build_request(dict(service.subentry.data), Measurement(temperature=1), NOW, NOW), CwopPacket)
