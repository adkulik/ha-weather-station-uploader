"""Data quality checks and rain from the counter."""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.weather_station_uploader.const import DOMAIN
from custom_components.weather_station_uploader.measurement import Measurement
from custom_components.weather_station_uploader.quality import QualityChecker
from custom_components.weather_station_uploader.rain import RainHistoryError, window_sums

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
NOW = datetime(2026, 11, 28, 10, 0, tzinfo=dt_util.UTC)


def test_ranges_and_gust():
    m = Measurement(temperature=85.0, humidity=0, pressure=1013, wind_speed=5, wind_gust=2, uv_index=3)
    issues = QualityChecker().check(m, NOW, {}, None, True)
    assert m.temperature is None and m.humidity is None and m.wind_gust is None
    assert m.pressure == 1013 and m.uv_index == 3
    assert set(issues) == {"temperature", "humidity", "wind_gust"}


def test_spike_then_recovery():
    q = QualityChecker()
    assert q.check(Measurement(temperature=3.0, pressure=1020), NOW, {}, None, True) == {}
    m = Measurement(temperature=14.0, pressure=1021)
    issues = q.check(m, NOW + timedelta(minutes=1), {}, None, True)
    assert m.temperature is None and "jump" in issues["temperature"] and m.pressure == 1021
    # The reference is older than 15 minutes: a real change is accepted again
    m = Measurement(temperature=14.0)
    assert q.check(m, NOW + timedelta(minutes=20), {}, None, True) == {}
    assert m.temperature == 14.0


def test_stale_and_off():
    m = Measurement(temperature=3.0, humidity=100)
    ages = {"temperature": timedelta(minutes=150)}
    issues = QualityChecker().check(m, NOW, ages, timedelta(minutes=120), False)
    assert m.temperature is None and "150 min" in issues["temperature"] and m.humidity == 100
    m = Measurement(temperature=99.0)
    assert QualityChecker().check(m, NOW, ages, None, False) == {} and m.temperature == 99.0


def test_window_sums_with_reset():
    t = lambda minutes: NOW - timedelta(minutes=minutes)  # noqa: E731
    samples = [
        (t(24 * 60), 10.0),  # value at the window start
        (t(600), 12.0),  # +2
        (t(300), 0.4),  # counter reset: +0.4
        (t(30), 1.4),  # +1.0
        (NOW, 1.4),
    ]
    one_h, day, today = window_sums(samples, [t(60), t(24 * 60), t(400)])
    assert (one_h, day, today) == (1.0, 3.4, 1.4)


async def _station(hass: HomeAssistant, **extra):
    hass.states.async_set("sensor.t", "4.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.cnt", "87.8", {"unit_of_measurement": "mm"})
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"name": "X", "temperature": "sensor.t", "rain_total": "sensor.cnt", **extra}
    )
    await hass.async_block_till_done()
    return r["result"]


async def test_station_fills_missing_rain(hass: HomeAssistant) -> None:
    with patch(
        "custom_components.weather_station_uploader.station.async_rain_from_counter",
        return_value=(0.2, 2.24, 1.0, 1.2),
    ):
        entry = await _station(hass)
        m = await entry.runtime_data.station.async_read()
    assert (m.rain_1h, m.rain_24h, m.rain_daily, m.rain_rate) == (0.2, 2.24, 1.0, 1.2)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.x_rain_last_24_hours_calculated").state == "2.24"
    assert hass.states.get("sensor.x_rain_rate_calculated").state == "1.2"
    assert hass.states.get("sensor.x_data_quality").state == "ok"


async def test_own_sensor_wins_and_history_error(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.d", "5.0", {"unit_of_measurement": "mm"})
    with patch(
        "custom_components.weather_station_uploader.station.async_rain_from_counter",
        return_value=(0.2, 2.24, 1.0, 1.2),
    ):
        entry = await _station(hass, rain_daily="sensor.d")
        m = await entry.runtime_data.station.async_read()
    assert m.rain_daily == 5.0 and m.rain_1h == 0.2

    station = entry.runtime_data.station
    station.last_read = None
    with patch(
        "custom_components.weather_station_uploader.station.async_rain_from_counter",
        side_effect=RainHistoryError("no history"),
    ):
        m = await station.async_read()
    assert m.rain_1h is None and station.quality == "problem"
    assert station.issues == {"rain_total": "no history"}
