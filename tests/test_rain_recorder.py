"""Rain sums from the real recorder (needs the recorder set up before hass)."""

from datetime import timedelta

from homeassistant.core import HomeAssistant


async def test_rain_from_recorder(recorder_mock, hass: HomeAssistant, freezer) -> None:
    """The real recorder query, with the counter rising and once reset."""
    from pytest_homeassistant_custom_component.components.recorder.common import (
        async_wait_recording_done,
    )

    from custom_components.weather_station_uploader.rain import async_rain_from_counter

    await hass.config.async_set_time_zone("Europe/Budapest")
    freezer.move_to("2026-11-28 08:00:00+00:00")  # 09:00 local
    for minutes, value in ((0, 10.0), (60, 11.0), (60, 0.2), (20, 0.7)):
        freezer.tick(timedelta(minutes=minutes))
        hass.states.async_set("sensor.cnt", str(value), {"unit_of_measurement": "mm"})
        await async_wait_recording_done(hass)
    freezer.tick(timedelta(minutes=5))
    # 08:00 10.0 | 09:00 11.0 (+1.0) | 10:00 0.2 (reset, +0.2) | 10:20 0.7 (+0.5) | now 10:25
    one_h, day, today, rate = await async_rain_from_counter(hass, "sensor.cnt")
    assert (one_h, day, today) == (0.7, 1.7, 1.7)
    # 10:15-10:25 window: +0.5 mm -> 3.0 mm/h
    assert rate == 3.0
