"""Tests for AWEKAS (WU Fastlink) and Windguru."""

import hashlib
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.weather_station_uploader.const import DOMAIN
from custom_components.weather_station_uploader.measurement import Measurement
from custom_components.weather_station_uploader.protocols import (
    URL_AWEKAS,
    URL_WINDGURU,
    build_request,
)

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
NOW = datetime(2026, 11, 28, 8, 40, 0, tzinfo=dt_util.UTC)
M = Measurement(
    temperature=4.3, humidity=91, pressure=1021.7, wind_direction=200.4,
    wind_speed=3.0, wind_gust=6.0, rain_1h=0.4, rain_daily=1.8, uv_index=0.5,
)


def q(req):
    return dict(parse_qsl(urlsplit(req.url).query))


def test_awekas_uses_wu_protocol():
    r = build_request({"service": "awekas", "station_id": "user", "key": "pw"}, M, NOW, NOW)
    p = q(r)
    assert r.base_url == URL_AWEKAS and r.check == "no_error"
    assert p["ID"] == "user" and p["PASSWORD"] == "pw" and p["dateutc"] == "now"
    assert p["tempf"] == "39.7" and p["baromin"] == "30.171" and p["dailyrainin"] == "0.071"


def test_windguru_hash_and_units():
    r = build_request(
        {"service": "windguru", "station_id": "my_uid", "key": "secret", "interval": "5"}, M, NOW, NOW
    )
    p = q(r)
    assert r.base_url == URL_WINDGURU and r.check == "no_error"
    assert "secret" not in r.url
    salt = p["salt"]
    assert salt == str(int(NOW.timestamp() * 1000))
    assert p["hash"] == hashlib.md5(f"{salt}my_uidsecret".encode()).hexdigest()
    assert p["uid"] == "my_uid" and p["interval"] == "300"
    assert p["wind_avg"] == "5.8" and p["wind_max"] == "11.7"  # knots
    assert p["wind_direction"] == "200" and p["temperature"] == "4.3"
    assert p["rh"] == "91" and p["mslp"] == "1021.7"


@pytest.mark.parametrize(("service", "title"), [("awekas", "AWEKAS (me)"), ("windguru", "Windguru (me)")])
async def test_flow(hass: HomeAssistant, service: str, title: str) -> None:
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"name": "X", "temperature": "sensor.t"})
    await hass.async_block_till_done()
    entry = r["result"]
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": service})
    assert r["step_id"] == service
    assert "help_url" in r["description_placeholders"]
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"station_id": "me", "key": "pw", "interval": "5"}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert next(iter(entry.subentries.values())).title == title


def test_password_services_use_https():
    assert URL_AWEKAS.startswith("https://")
    assert URL_WINDGURU.startswith("https://")
