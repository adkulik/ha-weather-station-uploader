"""End-to-end tests for Weather Uploader."""

from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.weather_station_uploader.const import DOMAIN, FAILURES_BEFORE_ISSUE
from custom_components.weather_station_uploader.measurement import Measurement
from custom_components.weather_station_uploader.protocols import build_request

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def _set_states(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.t", "12.3", {"unit_of_measurement": "°C", "device_class": "temperature"})
    hass.states.async_set("sensor.h", "81", {"unit_of_measurement": "%", "device_class": "humidity"})
    hass.states.async_set("sensor.p", "1016.4", {"unit_of_measurement": "hPa"})
    hass.states.async_set("sensor.wd", "NNW", {})
    hass.states.async_set("sensor.ws", "18", {"unit_of_measurement": "km/h"})
    hass.states.async_set("sensor.wg", "7.5", {"unit_of_measurement": "m/s"})
    hass.states.async_set("sensor.rd", "2.4", {"unit_of_measurement": "mm"})
    hass.states.async_set("sensor.sol", "12670", {"unit_of_measurement": "lx"})
    hass.states.async_set("sensor.uv", "unavailable", {})


async def _setup(hass: HomeAssistant, aioclient_mock, services):
    _set_states(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Home",
            "temperature": "sensor.t",
            "humidity": "sensor.h",
            "pressure": "sensor.p",
            "wind_direction": "sensor.wd",
            "wind_speed": "sensor.ws",
            "wind_gust": "sensor.wg",
            "rain_daily": "sensor.rd",
            "solar_radiation": "sensor.sol",
            "uv_index": "sensor.uv",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()

    for svc, extra in services:
        r = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "service"), context={"source": SOURCE_USER}
        )
        assert r["type"] is FlowResultType.FORM
        r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": svc})
        assert r["step_id"] == svc
        r = await hass.config_entries.subentries.async_configure(
            r["flow_id"], {"station_id": " ST1 ", "key": "s3cr?t&", "interval": "5", **extra}
        )
        assert r["type"] is FlowResultType.CREATE_ENTRY, r
        await hass.async_block_till_done()
    return entry


async def test_full_flow_and_upload(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php",
        text="success\n",
    )
    aioclient_mock.get("https://automata.idokep.hu/sendws.php", text="OK")
    entry = await _setup(
        hass,
        aioclient_mock,
        [("wunderground", {}), ("idokep", {"account_type": "normal", "upload_format": "idokep"})],
    )
    assert len(entry.subentries) == 2
    ent_reg = er.async_get(hass)
    ids = sorted(e.entity_id for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id))
    assert len(ids) == 2 * 6 + 1, ids  # + station data quality

    buttons = [i for i in ids if i.startswith("button.")]
    for b in buttons:
        await hass.services.async_call("button", "press", {"entity_id": b}, blocking=True)
    assert aioclient_mock.call_count == 2

    calls = {str(c[1]).split("?")[0]: c[1] for c in aioclient_mock.mock_calls}
    wu = dict(parse_qsl(urlsplit(str(calls[
        "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php"])).query))
    assert wu["ID"] == "ST1" and wu["PASSWORD"] == "s3cr?t&"
    assert wu["tempf"] == "54.1"
    assert wu["humidity"] == "81"
    assert wu["baromin"] == "30.014"
    assert wu["winddir"] == "338"
    assert wu["windspeedmph"] == "11.2"
    assert wu["windgustmph"] == "16.8"
    assert wu["dailyrainin"] == "0.094"
    assert wu["solarradiation"] == "100.0"
    assert "UV" not in wu
    idk = dict(parse_qsl(urlsplit(str(calls["https://automata.idokep.hu/sendws.php"])).query))
    assert idk["user"] == "ST1" and idk["hom"] == "12,30" and idk["szelero"] == "5,00"
    assert idk["szellokes"] == "7,50" and idk["napfeny"] == "100" and idk["csapdaily"] == "2,40"
    assert idk["tipus"] == "HA_Uploader"

    states = [hass.states.get(i) for i in ids if i.startswith("sensor.") and "status" in i]
    assert all(s.state == "ok" for s in states), states


async def test_failure_creates_issue_and_pause(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php",
        text="INVALIDPASSWORDID|Password or key and/or id are incorrect",
    )
    entry = await _setup(hass, aioclient_mock, [("wunderground", {})])
    service = next(iter(entry.runtime_data.services.values()))
    for _ in range(FAILURES_BEFORE_ISSUE):
        await service.async_upload()
    assert service.status == "error"
    assert "INVALIDPASSWORD" in service.last_error
    reg = ir.async_get(hass)
    assert reg.async_get_issue(DOMAIN, service.issue_id) is not None

    sw = next(e.entity_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
              if e.entity_id.startswith("switch."))
    await hass.services.async_call("switch", "turn_off", {"entity_id": sw}, blocking=True)
    assert service.status == "paused"
    assert reg.async_get_issue(DOMAIN, service.issue_id) is None


async def test_duplicate_and_reconfigure(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, [("metnet", {})])
    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": "metnet"})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"station_id": "st1", "key": "x", "interval": "5"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"

    sub = next(iter(entry.subentries.values()))
    r = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "service"), context={"source": "reconfigure", "subentry_id": sub.subentry_id}
    )
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"station_id": "1234", "key": "k", "interval": "1"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[sub.subentry_id].title == "Metnet (1234)"
    assert entry.subentries[sub.subentry_id].data["interval"] == "1"


async def test_options_flow(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(hass, aioclient_mock, [])
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"temperature": "sensor.p2"})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"temperature": "sensor.p2", "max_sensor_age": 120, "quality_checks": True}


def test_metesz_and_idokep_wu_urls() -> None:
    m = Measurement(temperature=0.0, humidity=50)
    now = datetime(2026, 11, 27, 19, 5, 7, tzinfo=dt_util.UTC)
    r = build_request({"service": "metesz", "station_id": "1000.1", "key": "p w"}, m, now, now)
    assert r.base_url == "https://metesz.met.hu/pws"
    assert "dateutc=2026-11-27+19%3A05%3A07" in r.query
    assert "PASSWORD=p+w" in r.query and "tempf=32.0" in r.query
    r = build_request({"service": "idokep", "station_id": "a", "key": "b", "account_type": "normal",
                       "upload_format": "wu"}, m, now, now)
    assert r.base_url.startswith("https://automata.idokep.hu/")
    r = build_request({"service": "idokep", "station_id": "a", "key": "b", "account_type": "pro",
                       "upload_format": "wu"}, m, now, now)
    assert r.base_url == "https://pro.idokep.hu/sendws.php"


async def test_diagnostics_hide_account_names(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.weather_station_uploader.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = await _setup(hass, aioclient_mock, [("idokep", {"account_type": "normal", "upload_format": "idokep"})])
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert list(diag["services"]) == ["idokep_1"]
    assert "ST1" not in repr(diag["services"])


async def test_awekas_german_login_error_fails(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.weather_station_uploader.protocols import URL_AWEKAS

    aioclient_mock.get(URL_AWEKAS, text="Benutzer/Passwort Fehler")
    entry = await _setup(hass, aioclient_mock, [("awekas", {})])
    sid = next(iter(entry.subentries))
    service = entry.runtime_data.services[sid]
    await service.async_upload()
    assert service.diagnostics()["last_error"]


def test_idokep_normal_and_pro_send_the_same() -> None:
    m = Measurement(temperature=10.0, rain_daily=2.4)
    now = dt_util.now()
    normal = dict(parse_qsl(urlsplit(build_request(
        {"service": "idokep", "station_id": "u", "key": "p", "account_type": "normal", "upload_format": "idokep"},
        m, now, now).url).query))
    pro = dict(parse_qsl(urlsplit(build_request(
        {"service": "idokep", "station_id": "u", "key": "p", "account_type": "pro"},
        m, now, now).url).query))
    assert normal["csapdaily"] == pro["csapdaily"] == "2,40"
    assert normal.keys() == pro.keys()


async def test_idokep_normal_and_pro_same_user(hass: HomeAssistant, aioclient_mock) -> None:
    entry = await _setup(
        hass,
        aioclient_mock,
        [
            ("idokep", {"account_type": "pro"}),
            ("idokep", {"account_type": "normal", "upload_format": "idokep"}),
        ],
    )
    titles = sorted(sub.title for sub in entry.subentries.values())
    assert titles == ["Időkép (ST1)", "Időkép Pro (ST1)"]

    r = await hass.config_entries.subentries.async_init((entry.entry_id, "service"), context={"source": SOURCE_USER})
    r = await hass.config_entries.subentries.async_configure(r["flow_id"], {"service": "idokep"})
    r = await hass.config_entries.subentries.async_configure(
        r["flow_id"], {"station_id": "st1", "key": "x", "interval": "5", "account_type": "pro"}
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"


async def test_log_hides_user_name(hass: HomeAssistant, aioclient_mock, caplog) -> None:
    import logging

    from custom_components.weather_station_uploader.protocols import URL_IDOKEP_PRO

    caplog.set_level(logging.DEBUG, logger="custom_components.weather_station_uploader")
    aioclient_mock.get(URL_IDOKEP_PRO, status=500, text="oops")
    entry = await _setup(hass, aioclient_mock, [("idokep", {"account_type": "pro"})])
    service = next(iter(entry.runtime_data.services.values()))
    for _ in range(FAILURES_BEFORE_ISSUE):
        await service.async_upload()
    assert "Időkép Pro upload has failed" in caplog.text
    assert "ST1" not in caplog.text


def test_sensor_selectors_filter_by_device_class() -> None:
    from custom_components.weather_station_uploader.config_flow import SENSOR_SELECTORS

    def classes(key):
        return SENSOR_SELECTORS[key].serialize()["selector"]["entity"].get("device_class")

    assert classes("wind_speed") == ["wind_speed", "speed"]
    assert classes("wind_direction") == ["wind_direction"]
    assert classes("rain_total") == ["precipitation"]
    assert classes("rain_rate") == ["precipitation_intensity"]
    assert classes("solar_radiation") == ["irradiance", "illuminance"]
    # No device class for UV: the key must be absent, an empty list hides everything
    assert classes("uv_index") is None
