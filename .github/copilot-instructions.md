# Weather Station Uploader

A Home Assistant custom integration (domain `weather_station_uploader`) that reads weather sensors already in Home Assistant and uploads them to weather networks: Időkép, Metnet, MET-ÉSZ, Weather Underground, AWEKAS, Windy, Windguru, WOW-BE, PWSWeather, Weathercloud, OpenWeatherMap and CWOP. It is distributed through HACS.

Many people use these networks' maps and forecasts, so wrong data is worse than no data.

## Layout

- `custom_components/weather_station_uploader/protocols.py`: builds the upload request of each network (URL, parameters, units, decimal separator). Pure functions, no I/O.
- `uploader.py`: runs one upload service; each service is independent of the others.
- `station.py`, `measurement.py`: read the sensors once for all services. `gust.py` keeps the gusts between uploads, `rain.py` works out rain totals from a rain counter.
- `quality.py`: drops frozen, impossible and suddenly jumping values.
- `tests/`: pytest tests built on `pytest-homeassistant-custom-component`.

## Rules for changes

- An unavailable, unknown or rejected value is left out of the upload. Never send a zero or an old value in its place.
- Each network gets its own units and number format. A change to a protocol must state the unit of every field and come with a test of the exact request that is sent.
- One network failing must not delay or stop the others.
- Station passwords, API keys and station IDs must not reach the log or the diagnostics. Many of these networks put the key in the URL, so URLs must be redacted before logging.
- Everything on the event loop is async; uploads use Home Assistant's shared aiohttp session.
- Texts live in `strings.json` and are mirrored in `translations/en.json` and `translations/hu.json`.
- A release is a new `version` in `manifest.json`. Code taken from other projects is listed in `THIRD_PARTY_LICENSES.md`.
- Checks that must pass: `python -m pytest -q`, plus hassfest and HACS validation.

## When you review a pull request

- Look for real defects first: wrong behaviour, unhandled `unavailable` / `unknown` / missing values, blocking I/O in the event loop, exceptions that would break setup or an update, and secrets (passwords, tokens, API keys, coordinates) that reach logs or diagnostics.
- Say what breaks and for whom. Skip style remarks that a formatter or linter would settle.
- Check that every user-visible text has both an English and a Hungarian version, and that the two say the same thing.
- If a change alters behaviour that the README describes, the README must change in the same pull request.
- Do not ask for new dependencies, new configuration options or wider refactors unless the change needs them.
- Check unit conversions by hand (°C/°F, hPa/inHg, m/s, km/h, mph, knots, mm/inch) and say which value you checked.
