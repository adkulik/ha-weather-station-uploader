<p align="center"><img src="https://raw.githubusercontent.com/adkulik/ha-weather-station-uploader/main/custom_components/weather_station_uploader/brand/icon.png" alt="Weather Station Uploader logo" width="128"></p>

# ⛅ Weather Station Uploader (Home Assistant integration)

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=adkulik&repository=ha-weather-station-uploader&category=integration)
[![GitHub release](https://img.shields.io/github/v/release/adkulik/ha-weather-station-uploader)](https://github.com/adkulik/ha-weather-station-uploader/releases)
[![License](https://img.shields.io/github/license/adkulik/ha-weather-station-uploader)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-adkulik-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/adkulik)
[![GitHub Sponsors](https://img.shields.io/badge/GitHub%20Sponsors-adkulik-EA4AAA?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/adkulik)

This Home Assistant integration sends your weather sensors to several weather networks at once, configured entirely from the UI:

* **[Időkép](https://www.idokep.hu)** (Hungary's largest weather network; Normal and Pro accounts, native or Weather Underground format)
* **[Metnet](https://www.metnet.hu)** (Hungarian weather community)
* **[MET-ÉSZ](https://metesz.met.hu)** (the volunteer observer network of HungaroMet, the Hungarian Meteorological Service)
* **[Weather Underground](https://www.wunderground.com)**
* **[AWEKAS](https://www.awekas.at)** (Austrian weather network, popular across Central Europe)
* **[Windy](https://stations.windy.com)**
* **[Windguru](https://stations.windguru.cz)** (wind network for kiters, surfers and paragliders)
* **[WOW-BE](https://wow.meteo.be)** (the observation network of the Belgian RMI/KMI)
* **[PWSWeather](https://www.pwsweather.com)**
* **[Weathercloud](https://weathercloud.net)**
* **[OpenWeatherMap](https://openweathermap.org)**
* **[CWOP](http://www.wxqa.com)** (Citizen Weather Observer Program, NOAA)

### Where does the data come from?

The integration doesn't talk to your weather station directly. It reads **Home Assistant sensors**, so any station whose readings are already in Home Assistant works, whatever the brand or connection. For example:

* **Ecowitt / Fine Offset** (and rebrands like Froggit, Ambient, Misol) via the built-in *Ecowitt* integration
* **Netatmo** via the built-in *Netatmo* integration
* **Davis** via the *WeatherLink* integration
* **Tempest (WeatherFlow)**, **Shelly**, **Zigbee/Z-Wave** sensors, an **ESPHome** DIY station, or values from a **REST/MQTT** feed
* …or anything else that shows up as a sensor in Home Assistant

Sensors from different devices can be mixed, e.g. temperature from a Zigbee sensor and wind from an Ecowitt anemometer. Only the temperature is required; everything else is optional. Units are converted automatically.

You pick your station's sensors once, then add each site as an upload service. The integration takes care of the rest:

* Every site gets the data in its own format and units (°C/°F, hPa/inHg, m/s/mph, mm/inch, decimal comma or point).
* Each service has its own schedule and is uploaded independently. If one site is down, the others still get the data.
* Unavailable/unknown sensors are left out of the upload, so no fake zeros are sent.
* **Wind gusts aren't lost between uploads:** the integration records every wind speed and gust change, so each site can get the highest gust and the average wind speed of a time window, not just the value at the moment of the upload. See [Wind](#wind).
* **Data quality checks:** a frozen temperature or pressure sensor, impossible values (e.g. 85 °C, 0 % humidity, gusts below the wind speed) and sudden jumps are dropped instead of being uploaded. A *Data quality* sensor shows what was dropped and why.
* **Rain from one counter:** give it your station's ever-increasing rain counter and it calculates the last-hour, last-24-hour and today's rain and the rain rate from the recorded history, so you don't need helper sensors for them.
* Each service is a device with a status, last successful upload, last error and uploads-today sensor, a switch to pause it and an *Upload now* button.
* After 10 failed uploads in a row a Repairs issue tells you which site is failing.
* Passwords and keys are never written to the log and are redacted from diagnostics.

> This integration replaces the [Weather Station Uploader blueprint](https://github.com/adkulik/ha-weather-uploader). See [Migrating from the blueprint](#-migrating-from-the-blueprint).

---

## ❗ Please upload only reliable data

These networks' maps and forecasts are used by a lot of people every day. **Only start uploading if your sensors are sited according to meteorological standards.** Badly placed instruments (a thermometer in the sun, an anemometer next to a wall) produce wrong data and hurt the whole network.

* **Temperature / humidity:** 2 m above ground, in the shade, in a proper radiation shield. Never mounted on a wall, concrete or any surface that radiates heat.
* **Anemometer:** in open terrain, ideally 10 m high, or at least 2–3 m above nearby obstacles (roofs, trees).
* **Rain gauge:** on open, level ground, about 1–1.5 m high, not shielded by buildings or trees.
* **Barometer:** may be indoors, but always send **sea-level (relative) pressure** as *Pressure*. Station (absolute) pressure is a separate, optional sensor.

---

## ⚠️ Step 1: Prerequisites

Requires **Home Assistant 2026.2 or newer**.

An account on each site you want to upload to:

* **[Időkép](https://www.idokep.hu):** an advanced-level account, [register here](https://www.idokep.hu/regisztracio?szint=halado) (this creates a *Normal* account).
* **[Metnet](https://www.metnet.hu):** your Station ID and key are on the station settings page, under *Weather Underground protokollal küldő állomás*.
* **[MET-ÉSZ](https://metesz.met.hu):** open your station's **location** and its *Beállítás* (settings) tab for the PWS ID and the fixed password you set there ([guide, Hungarian](https://docs.google.com/document/d/1tJW0m9SudvlGxoeCq2PnnRyquk1i1p9iz93StwaQMNY)).
* **[Weather Underground](https://www.wunderground.com):** your Station ID and Station Key are on the [My Devices](https://www.wunderground.com/member/devices) page.
* **[AWEKAS](https://www.awekas.at/main/en/join/):** register your station and set its *Report mode* to **WU Fastlink**. You log in with your AWEKAS user name and password. In the sensor list, switch off what the integration doesn't send (air quality, inside humidity, extra/soil/leaf sensors).
* **[Windy](https://stations.windy.com):** register your station there for the Station ID and Station password.
* **[Windguru](https://stations.windguru.cz):** register your station with the station type *Other (upload API)*, choosing a station UID and password.
* **[WOW-BE](https://wow.meteo.be):** the Site ID and Authentication Key (PIN or password) are in your site settings.
* **[PWSWeather](https://dashboard.pwsweather.com):** the Station ID and API key are shown with your station.
* **[Weathercloud](https://weathercloud.net):** the WID and Key are in your device settings.
* **[OpenWeatherMap](https://home.openweathermap.org/api_keys):** only an API key. The integration creates the station at your Home Assistant location (or reuses one with the same name).
* **[CWOP](http://www.wxqa.com/SIGN-UP.html):** request an ID (e.g. FW1234); no password is needed.

No `configuration.yaml` change is needed.

---

## 🚀 Step 2: Install

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=adkulik&repository=ha-weather-station-uploader&category=integration)

Or open **HACS**, search for **Weather Station Uploader**, download it and **restart Home Assistant**. It is in the HACS default list, so no custom repository is needed.

### Manual

Copy the `custom_components/weather_station_uploader` folder into your Home Assistant `config/custom_components` folder and **restart Home Assistant**.

---

## ⚙️ Step 3: Configure

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=weather_station_uploader)

1. Go to **Settings → Devices & services → Add integration** and pick **Weather Station Uploader**.
2. Give the station a name and pick its sensors. Only the outdoor temperature is required; anything left empty is simply not uploaded. You can change the sensors, and the data-quality settings, later with **Configure**.
   * *Rain:* setting only the **rain counter** is enough: the 1-hour, 24-hour and daily rain and the rain rate (rain in the last 10 minutes × 6) you leave empty are calculated from its history (the counter must be recorded by the Recorder, which is the default).
3. On the integration page, click **Add upload service** for each site, pick the site and fill in its credentials and how often to upload (every 1, 2, 5, 10 or 15 minutes).
   * *Időkép – Account type:* Normal or Pro.
   * *Időkép – Upload format (Normal only):* Időkép format (24-hour rain) or Weather Underground format (daily rain; only this one shows solar radiation as global radiation on Időkép).
   * *Windy, PWSWeather, CWOP:* at most every 5 minutes. *Weathercloud:* at most every 10 minutes (free accounts).
   * *CWOP:* the coordinates are sent in a public APRS packet; they default to your Home Assistant location.
   * *Windguru:* the password itself is never sent, only a salted MD5 hash of it.

Credentials can be changed any time with the service's **Reconfigure** option.

### Formats and units

Units are read from each sensor and converted. Wind direction can be degrees (0–360) or a compass point in English (N, NNE …) or Hungarian (É, ÉK, K, DK, D, DNY, NY, ÉNY). Lux sensors are approximately converted to W/m².

| Data | Időkép format | WU format (Metnet, MET-ÉSZ, Weather Underground, AWEKAS, Időkép WU, PWSWeather) | Also used by |
|---|---|---|---|
| Outdoor temperature (required) | `hom` (°C) | `tempf` (°F) | all (Windguru: `temperature`, °C) |
| Humidity | `rh` (%) | `humidity` (%) | all (Windguru: `rh`) |
| Dew point (calculated) | – | `dewptf` (°F) | Windy, WOW-BE, Weathercloud, OpenWeatherMap |
| Pressure (sea level) | `p` (hPa) | `baromin` (inHg) | all (Windguru: `mslp`, hPa) |
| Station pressure (absolute) | – | – | Windy, WOW-BE |
| Indoor temperature | `inhom` (°C) | `indoortempf` (°F) | Weathercloud |
| Wind direction | `szelirany` (°) | `winddir` (°) | all (Windguru: `wind_direction`) |
| Wind speed | `szelero` (m/s) | `windspeedmph` (mph) | all (Windguru: `wind_avg`, knots) |
| Wind gust (highest since the last upload) | `szellokes` (m/s) | `windgustmph` (mph) | all (Windguru: `wind_max`, knots; CWOP: highest of the last 5 minutes) |
| Wind gust, last 10 minutes | – | `windgustmph_10m` (mph) | – |
| Rain, last 1 hour | `csap1h` (mm) | `rainin` (in) | Windy, CWOP, OpenWeatherMap |
| Rain rate | – | – | WOW-BE, Weathercloud |
| Rain, last 24 hours | `csap` (mm) | – | CWOP, OpenWeatherMap |
| Rain since midnight | `csapdaily` (mm) | `dailyrainin` (in) | WOW-BE, Weathercloud, CWOP |
| Rain counter (total) | `csaptotal` (mm) | – | – |
| Solar radiation | `napfeny` (integer W/m²) | `solarradiation` (W/m²) | Windy, WOW-BE, Weathercloud, CWOP |
| UV index | `uv` | `UV` | Windy, WOW-BE, Weathercloud |

Set the *Rain since midnight* sensor, or the rain counter: almost every site uses it as daily rain, including Időkép (`csapdaily`).

### Wind

Each upload service has a collapsed **Wind** section (also under **Reconfigure**) that sets how that site gets the wind. The defaults follow what each site expects:

| Site | Wind speed | Wind gust |
|---|---|---|
| Időkép, MET-ÉSZ | 10-minute average | highest of the last 10 minutes |
| Windguru | average of the upload interval | highest since the last upload |
| CWOP (fixed) | 1-minute average | highest of the last 5 minutes |
| all others | current value | highest since the last upload |

* **Wind speed:** current value, 1-, 2- or 10-minute average, or the average of the upload interval. Averages are time-weighted: each value counts for as long as it was the sensor's state.
* **Wind gust:** highest since the last successful upload, or of the last 5 or 10 minutes. Impossible values are left out, and a gust below the wind speed is never sent.
* Weather Underground protocol sites also get `windgustmph_10m`, the highest gust of the last 10 minutes.
* Wind values are kept for 15 minutes in memory, so after a Home Assistant restart the windows fill up again.
* Wind direction is always the selected sensor's current value (use your station's averaged direction sensor if it has one).

### Data quality

The station has its own device with a **Data quality** sensor (*OK* / *Dropped values*; the `issues` attribute lists each dropped value with the reason) and, when a rain counter is set, the four calculated rain sensors. The checks, both adjustable under **Configure**:

* **Stale data limit** (default 120 minutes, 0 = off): if the temperature or pressure sensor hasn't reported for this long, its value isn't uploaded; without temperature nothing is uploaded. Humidity, wind, sun and UV aren't checked, since they can legitimately stay the same for hours.
* **Drop impossible values and sudden jumps** (default on): values outside physical limits, gusts below the wind speed, and jumps of more than 8 °C or 6 hPa within 15 minutes.

---

## 🔁 Migrating from the blueprint

The integration doesn't touch your blueprint automation, so both can run while you switch over:

1. Install the integration and set up your station with the same sensors.
2. Add the upload services with the same credentials as in the blueprint.
3. Once the services show **OK**, disable (or delete) the blueprint automation.
4. If nothing else uses it, remove the `rest_command.weather_upload` entry from `configuration.yaml` and restart Home Assistant.

---

## 🛠️ Troubleshooting

* Each service's **Status** sensor shows *OK*, *Error*, *No temperature data* or *Paused*; **Last error** shows the site's answer.
* **Settings → Devices & services → Weather Station Uploader → ⋮ → Download diagnostics** gives a redacted report to attach to an issue.
* Please report problems on the [issue tracker](https://github.com/adkulik/ha-weather-station-uploader/issues).

---

## ☕ Support

This integration is free and will stay free. If you find it useful, you can support further development:

<a href="https://buymeacoffee.com/adkulik"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="50"></a>
<a href="https://github.com/sponsors/adkulik"><img src="https://raw.githubusercontent.com/adkulik/ha-weather-station-uploader/main/images/github-sponsors-button.png" alt="Sponsor on GitHub" height="50"></a>

---

## 🙏 Credits

The Windy, WOW-BE, PWSWeather, Weathercloud, OpenWeatherMap and CWOP upload protocols follow [lancer73/ha-weather-uploader](https://github.com/lancer73/ha-weather-uploader) (MIT License, © Roel Gloudemans, see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)). Thank you!

---

## 📋 Changelog

### 0.6.1 (2026-12-29)

* README: new header and a Support section with Buy Me a Coffee and GitHub Sponsors. Nothing else has changed.

### 0.6.0 (2026-12-11)

* **Wind settings per service.** Each upload service has a collapsed *Wind* section where you choose how it gets the wind speed (current value, 1-, 2- or 10-minute average, or the average of the upload interval) and the gust (highest since the last upload, or of the last 5 or 10 minutes). The defaults are the previous behaviour, so nothing changes unless you change them. CWOP is fixed by the APRS format (1-minute average, 5-minute gust).
* Wind values are kept for 15 minutes, so a 15-minute upload interval is fully covered (Windguru's `wind_max` used to cover only the last 10 minutes).

### 0.5.4 (2026-12-11)

* **MET-ÉSZ** gets the highest gust of the last 10 minutes as `windgustmph` too, like Időkép, so both its wind values follow the 10-minute standard.

### 0.5.3 (2026-12-11)

* **MET-ÉSZ** gets the average wind speed of the last 10 minutes.
* **Windguru** gets the average wind speed of its upload interval as `wind_avg`, as its API defines it.
* **CWOP** gets the 1-minute average wind speed, the sustained wind of the APRS weather format.

### 0.5.2 (2026-12-11)

* **Időkép** (Normal and Pro, both formats) now gets the wind the way weather services report it: the **highest gust of the last 10 minutes** and the **average wind speed of the last 10 minutes** (time-weighted, so a value the sensor repeats doesn't count twice). The other sites are unchanged.

### 0.5.1 (2026-12-11)

* Weather Underground protocol sites (Weather Underground, Metnet, MET-ÉSZ, AWEKAS, PWSWeather, Időkép WU format) also get `windgustmph_10m`, the highest gust of the last 10 minutes.
* CWOP gets the highest gust of the last 5 minutes, as the APRS weather format defines it, whatever the upload interval.

### 0.5.0 (2026-12-11)

* **Wind gusts are no longer lost between uploads.** The integration records every change of the gust sensor, and each service sends the highest gust since its last successful upload (looking back at most 10 minutes), instead of the value at the moment of the upload. For example an Ecowitt gateway pushes a new gust every 15 seconds, but a 5-minute upload used to send only one of those 20 values. Impossible values are left out, and the peak is never sent if it is below the wind speed.
* Diagnostics show each service's gust window (since when, how many values, the peak).

### 0.4.9 (2026-12-02)

* Időkép Normal accounts upload to Időkép's new address, `automata.idokep.hu/sendws.php`. The old `idokep.hu` address no longer accepts the data.

### 0.4.7 (2026-11-29)

* Fix: the wind, rain, sun and UV fields listed hardly any sensors. They now list the sensors of the matching device class: wind speed and gust `wind_speed` or `speed`, wind direction `wind_direction`, rain `precipitation`, rain rate `precipitation_intensity`, solar radiation `irradiance` or `illuminance`. UV index has no device class, so it lists every sensor.
* Each sensor field's description shows the device classes it accepts.

### 0.4.6 (2026-11-29)

* Reverts 0.4.5: temperature, humidity and pressure again only list sensors of the matching device class (pressure accepts both `atmospheric_pressure` and `pressure`). The other fields still list every sensor.

### 0.4.5 (2026-11-29)

* Every sensor field listed all `sensor`, `number` and `input_number` entities, without device-class filtering (reverted in 0.4.6).

### 0.4.4 (2026-11-29)

* The log names only the site (e.g. *Időkép Pro*), never the station ID or user name, so logs can be shared safely.

### 0.4.3 (2026-11-29)

* Időkép Pro accounts now get the daily rain (`csapdaily`) too, so Normal and Pro uploads in Időkép format are identical; only the address differs.
* A Normal and a Pro Időkép account can be set up side by side, even with the same user name. Pro uploads are named *Időkép Pro*.

### 0.4.2 (2026-11-28)

* Időkép: daily rain (since midnight) is documented as `csapdaily` in Időkép's own format, and is no longer sent to Pro accounts, which don't take it.

### 0.4.1 (2026-11-28)

* AWEKAS and Windguru uploads now go over HTTPS, so every site with a password is encrypted.
* AWEKAS login errors (reported in German) are now recognised as failed uploads.
* Diagnostics no longer show the station ID or user name in the service titles.

### 0.4.0 (2026-11-28)

First version of the integration, the successor of the [3.1 blueprint](https://github.com/adkulik/ha-weather-uploader).

* UI setup: a station with its sensors, and each site as its own upload service with its own schedule.
* Sites: Időkép, Metnet, MET-ÉSZ, Weather Underground, plus the new **AWEKAS**, **Windy**, **Windguru**, **WOW-BE**, **PWSWeather**, **Weathercloud**, **OpenWeatherMap** and **CWOP**.
* New optional sensors: station (absolute) pressure and rain rate.
* Per-service status sensors, pause switch and *Upload now* button; Repairs issue after 10 failures in a row; redacted diagnostics.
* Data quality checks (stale, impossible and jumping values) with a *Data quality* sensor.
* Last-hour, last-24-hour and today's rain, and the rain rate, calculated from a single rain counter.
* No `configuration.yaml` entry needed.
