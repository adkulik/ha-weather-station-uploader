"""The highest gust between uploads is sent, not only the current value."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlsplit

import pytest
from homeassistant.core import HomeAssistant

from custom_components.weather_station_uploader.gust import GUST_WINDOW, GustTracker, SpeedHistory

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


def test_speed_mean_is_time_weighted() -> None:
    h = SpeedHistory()
    h.add(2.0, T0 - timedelta(minutes=3))  # valid from before the window
    h.add(4.0, T0 + timedelta(minutes=5))
    now = T0 + timedelta(minutes=10)
    # 5 minutes of 2 m/s and 5 minutes of 4 m/s, whatever the number of reports
    assert h.mean(now, GUST_WINDOW) == pytest.approx(3.0)
    # a value repeated by the sensor doesn't add weight
    h.add(4.0, T0 + timedelta(minutes=9))
    assert h.mean(now, GUST_WINDOW) == pytest.approx(3.0)


def test_speed_mean_with_short_history() -> None:
    h = SpeedHistory()
    assert h.mean(T0, GUST_WINDOW) is None
    h.add(5.0, T0)
    assert h.mean(T0, GUST_WINDOW) == 5.0  # just started: the current value
    h.add(1.0, T0 + timedelta(minutes=1))
    assert h.mean(T0 + timedelta(minutes=2), GUST_WINDOW) == pytest.approx(3.0)
    # a shorter window only sees the last minute
    assert h.mean(T0 + timedelta(minutes=2), timedelta(minutes=1)) == pytest.approx(1.0)


async def test_idokep_sends_10_minute_gust_and_average_speed(
    hass: HomeAssistant, aioclient_mock
) -> None:
    url = "https://automata.idokep.hu/sendws.php"
    aioclient_mock.get(url, text="Feltoltes sikeres")
    aioclient_mock.get(WU, text="success")
    entry = await _setup(
        hass,
        aioclient_mock,
        [("idokep", {"account_type": "normal", "upload_format": "idokep"}), ("wunderground", {})],
    )
    services = {s.service: s for s in entry.runtime_data.services.values()}
    attrs = {"unit_of_measurement": "m/s"}
    hass.states.async_set("sensor.wg", "12", attrs)
    hass.states.async_set("sensor.wg", "6", attrs)
    hass.states.async_set("sensor.ws", "2", attrs)
    await hass.async_block_till_done()
    # both upload once; the next minute only a weaker gust comes
    await services["idokep"].async_upload()
    await services["wunderground"].async_upload()
    hass.states.async_set("sensor.wg", "7", attrs)
    await hass.async_block_till_done()
    await services["idokep"].async_upload()
    await services["wunderground"].async_upload()

    calls = [str(c[1]) for c in aioclient_mock.mock_calls]
    idk = dict(parse_qsl(urlsplit([c for c in calls if c.startswith(url)][-1]).query))
    wu = dict(parse_qsl(urlsplit([c for c in calls if c.startswith(WU)][-1]).query))
    assert idk["szellokes"] == "12,00"  # the 10-minute peak
    assert wu["windgustmph"] == "15.7"  # 7 m/s: other sites keep the since-last-upload peak
    # speed: a time-weighted average of the last 10 minutes, here between 18 km/h (5 m/s) and 2 m/s
    # (it keeps moving with the clock, so only its range is checked)
    sent = float(idk["szelero"].replace(",", "."))
    assert 2.0 < sent < 5.0
    assert wu["windspeedmph"] == "4.5"  # 2 m/s, the current value


def test_site_wind_rules() -> None:
    """Which site gets which average: Időkép and MET-ÉSZ 10 min, Windguru its interval, CWOP 1 min."""
    from types import SimpleNamespace

    from custom_components.weather_station_uploader.measurement import Measurement
    from custom_components.weather_station_uploader.uploader import UploadService

    asked: list[timedelta] = []

    def mean(now, window):
        asked.append(window)
        return 3.0

    station = SimpleNamespace(mean_wind_speed=mean)
    expected = {
        "idokep": (timedelta(minutes=10), 9.0),
        "metesz": (timedelta(minutes=10), 9.0),
        "windguru": (timedelta(minutes=15), 5.0),
        "cwop": (timedelta(minutes=1), 5.0),
        "wunderground": (None, 5.0),
    }
    for service, (window, gust) in expected.items():
        asked.clear()
        stub = SimpleNamespace(
            service=service,
            station=station,
            subentry=SimpleNamespace(data={"interval": "15"}),
            last_gust_window={},
        )
        m = Measurement(wind_speed=2.0, wind_gust=5.0, wind_gust_10m=9.0)
        UploadService._use_site_wind_rules(stub, m)
        if window is None:
            assert asked == [] and m.wind_speed == 2.0
        else:
            assert asked == [window] and m.wind_speed == 3.0
        assert m.wind_gust == gust  # Időkép and MET-ÉSZ switch to the 10-minute gust
