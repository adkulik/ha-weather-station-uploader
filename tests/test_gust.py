"""The highest gust between uploads is sent, not only the current value."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlsplit

import pytest
from homeassistant.core import HomeAssistant

from custom_components.weather_station_uploader.gust import GUST_WINDOW, GustTracker

from .test_integration import _setup

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

WU = "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php"
T0 = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)


def test_tracker_peak_since_and_window() -> None:
    g = GustTracker()
    for sec, value in ((10, 4.0), (25, 9.0), (40, 6.0)):
        g.add(value, T0 + timedelta(seconds=sec))
    now = T0 + timedelta(seconds=60)
    assert g.peak(T0, now) == (9.0, 3)
    # only what came after the last upload
    assert g.peak(T0 + timedelta(seconds=30), now) == (6.0, 1)
    # nothing new: no peak, the current value is used
    assert g.peak(now, now) == (None, 0)


def test_tracker_looks_back_at_most_the_window() -> None:
    g = GustTracker()
    g.add(20.0, T0)
    g.add(5.0, T0 + GUST_WINDOW)
    later = T0 + GUST_WINDOW + timedelta(minutes=1)
    # an hour-long outage must not send a 20 m/s gust from long ago
    assert g.peak(T0 - timedelta(hours=1), later) == (5.0, 1)


async def _wu_gust(hass, aioclient_mock, service) -> str:
    before = aioclient_mock.call_count
    await service.async_upload()
    assert aioclient_mock.call_count == before + 1
    url = str(aioclient_mock.mock_calls[-1][1])
    return dict(parse_qsl(urlsplit(url).query))["windgustmph"]


async def test_upload_sends_peak_since_last_upload(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(WU, text="success")
    entry = await _setup(hass, aioclient_mock, [("wunderground", {})])
    service = next(iter(entry.runtime_data.services.values()))
    attrs = {"unit_of_measurement": "m/s"}

    # gateway pushes between two uploads: 12 m/s is gone by upload time
    for value in ("9", "12", "6"):
        hass.states.async_set("sensor.wg", value, attrs)
    await hass.async_block_till_done()
    assert await _wu_gust(hass, aioclient_mock, service) == "26.8"  # 12 m/s, not 6

    # after a successful upload only the new values count
    hass.states.async_set("sensor.wg", "8", attrs)
    await hass.async_block_till_done()
    assert await _wu_gust(hass, aioclient_mock, service) == "17.9"  # 8 m/s
    assert service.diagnostics()["gust_window"]["samples"] == 1
    # ...but the 10-minute gust still has the 12 m/s from the previous minute
    url = str(aioclient_mock.mock_calls[-1][1])
    assert dict(parse_qsl(urlsplit(url).query))["windgustmph_10m"] == "26.8"


async def test_impossible_gust_never_becomes_the_peak(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(WU, text="success")
    entry = await _setup(hass, aioclient_mock, [("wunderground", {})])
    service = next(iter(entry.runtime_data.services.values()))
    attrs = {"unit_of_measurement": "m/s"}
    for value in ("250", "9"):
        hass.states.async_set("sensor.wg", value, attrs)
    await hass.async_block_till_done()
    assert await _wu_gust(hass, aioclient_mock, service) == "20.1"  # 9 m/s


def test_cwop_sends_5_minute_gust_and_wu_the_10_minute_one() -> None:
    from custom_components.weather_station_uploader.measurement import Measurement
    from custom_components.weather_station_uploader.protocols import cwop_packet, wu_params

    m = Measurement(temperature=10.0, wind_speed=2.0, wind_gust=4.0, wind_gust_5m=6.0, wind_gust_10m=9.0)
    packet = cwop_packet(m, "FW1234", 47.7, 19.5, T0).packet
    assert "g013" in packet  # 6 m/s = 13.4 mph
    wu = dict(wu_params(m))
    assert wu["windgustmph"] == "8.9" and wu["windgustmph_10m"] == "20.1"
    # without the windowed values the current gust is used
    assert "g009" in cwop_packet(Measurement(temperature=10.0, wind_gust=4.0), "FW1234", 47.7, 19.5, T0).packet
    assert "windgustmph_10m" not in dict(wu_params(Measurement(temperature=10.0, wind_gust=4.0)))
