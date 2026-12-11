"""Runtime for one upload service (one config subentry)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    ACCOUNT_PRO,
    CONF_ACCOUNT_TYPE,
    CONF_INTERVAL,
    CONF_SERVICE,
    CONF_STATION_ID,
    DEFAULT_INTERVAL,
    DOMAIN,
    FAILURES_BEFORE_ISSUE,
    REQUEST_TIMEOUT,
    SERVICE_CWOP,
    SERVICE_IDOKEP,
    SERVICE_METESZ,
    SERVICE_NAMES,
    SERVICE_WINDGURU,
)
from .gust import GUST_WINDOW
from .measurement import Measurement
from .protocols import CwopPacket, UploadRequest, build_request
from .station import Station

_LOGGER = logging.getLogger(__name__)

STATUS_WAITING = "waiting"
STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_NO_DATA = "no_data"
STATUS_PAUSED = "paused"
STATUSES = [STATUS_WAITING, STATUS_OK, STATUS_ERROR, STATUS_NO_DATA, STATUS_PAUSED]


class UploadService:
    """Uploads the station data to one service on a fixed schedule."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        subentry: ConfigSubentry,
        station: Station,
    ) -> None:
        self.hass = hass
        self.station = station
        self.entry = entry
        self.subentry = subentry
        self.service: str = subentry.data[CONF_SERVICE]
        self.service_name = SERVICE_NAMES[self.service]

        self.enabled = True
        self.status = STATUS_WAITING
        self.last_attempt: datetime | None = None
        self.last_success: datetime | None = None
        self.last_error: str | None = None
        self.last_response: str | None = None
        self.consecutive_failures = 0
        self.uploads_today = 0
        self._today = dt_util.now().date()
        self.last_measurement: Measurement | None = None
        self.last_gust_window: dict[str, Any] | None = None
        self._started = dt_util.utcnow()

        self._listeners: list[CALLBACK_TYPE] = []
        self._unsub_timer: CALLBACK_TYPE | None = None
        self._lock = asyncio.Lock()

    @property
    def log_name(self) -> str:
        """Name for the log: the site (and Időkép account type), never the
        subentry title, which holds the station ID / user name."""
        if (
            self.service == SERVICE_IDOKEP
            and self.subentry.data.get(CONF_ACCOUNT_TYPE) == ACCOUNT_PRO
        ):
            return f"{self.service_name} Pro"
        return self.service_name

    @property
    def issue_id(self) -> str:
        return f"upload_failing_{self.subentry.subentry_id}"

    # ---- listeners -------------------------------------------------------
    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> Callable[[], None]:
        self._listeners.append(update)

        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # ---- schedule --------------------------------------------------------
    @callback
    def async_start(self) -> None:
        minutes = int(self.subentry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        self._unsub_timer = async_track_time_change(
            self.hass, self._scheduled, minute=f"/{minutes}", second=0
        )

    @callback
    def async_stop(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None

    async def _scheduled(self, _now: datetime) -> None:
        if self.enabled:
            await self.async_upload()

    @callback
    def async_set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self.status = STATUS_PAUSED
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
        elif self.status == STATUS_PAUSED:
            self.status = STATUS_WAITING
        self._notify()

    # ---- upload ----------------------------------------------------------
    async def async_upload(self) -> None:
        """Read the sensors and send one upload."""
        if self._lock.locked():
            return
        async with self._lock:
            await self._upload()
        self._notify()

    async def _upload(self) -> None:
        now_local = dt_util.now()
        if now_local.date() != self._today:
            self._today = now_local.date()
            self.uploads_today = 0

        measurement = await self.station.async_read()
        self._use_peak_gust(measurement)
        self._use_site_wind_rules(measurement)
        self.last_measurement = measurement
        if measurement.temperature is None:
            self.status = STATUS_NO_DATA
            return

        request = build_request(
            dict(self.subentry.data), measurement, now_local, dt_util.utcnow()
        )
        self.last_attempt = dt_util.utcnow()
        try:
            if isinstance(request, CwopPacket):
                await self._send_cwop(request)
            else:
                await self._send_http(request)
        except UploadError as err:
            self._failed(str(err))
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            # Never log the URL: it carries the password
            self._failed(type(err).__name__ if not str(err) else _strip_query(str(err)))
        else:
            self._succeeded()

    def _use_peak_gust(self, m: Measurement) -> None:
        """Send the highest gust since the last successful upload, not just the current one.

        Also fills in the last 10 and 5 minutes' highest gust, for the protocols
        that have a field for it (WU windgustmph_10m, the CWOP 5-minute gust).
        """
        now = dt_util.utcnow()
        current = m.wind_gust
        since = self.last_success or self._started
        peak, samples = self.station.peak_gust(since, now)
        self.last_gust_window = {
            "since": max(since, now - GUST_WINDOW),
            "samples": samples,
            "peak": peak,
            "current": current,
        }
        m.wind_gust = self._highest(m, peak, current)
        m.wind_gust_10m = self._highest(
            m, self.station.peak_gust(now - timedelta(minutes=10), now)[0], current
        )
        m.wind_gust_5m = self._highest(
            m, self.station.peak_gust(now - timedelta(minutes=5), now)[0], current
        )

    def _use_site_wind_rules(self, m: Measurement) -> None:
        """Wind the way some sites define it (the others get the current speed).

        * Időkép: the last 10 minutes' highest gust and average speed.
        * MET-ÉSZ: the last 10 minutes' highest gust and average speed.
        * Windguru: the average speed of the upload interval (wind_avg).
        * CWOP: the 1-minute sustained speed of the APRS weather format.
        """
        if self.service in (SERVICE_IDOKEP, SERVICE_METESZ) and m.wind_gust_10m is not None:
            m.wind_gust = m.wind_gust_10m
        minutes = {
            SERVICE_IDOKEP: 10,
            SERVICE_METESZ: 10,
            SERVICE_WINDGURU: int(self.subentry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL)),
            SERVICE_CWOP: 1,
        }.get(self.service)
        if minutes is None or m.wind_speed is None:
            return
        mean = self.station.mean_wind_speed(dt_util.utcnow(), timedelta(minutes=minutes))
        if mean is not None:
            m.wind_speed = mean
        if self.last_gust_window is not None:
            self.last_gust_window[f"wind_speed_{minutes}m_avg"] = m.wind_speed

    def _highest(self, m: Measurement, peak: float | None, current: float | None) -> float | None:
        """The larger of the recorded peak and the current gust (which passed the checks)."""
        if peak is None or (current is not None and peak <= current):
            return current
        if (
            self.station.plausibility_checks
            and m.wind_speed is not None
            and peak + 0.1 < m.wind_speed
        ):
            return current  # same rule as the quality check: a gust can't be below the wind speed
        return peak

    async def _send_http(self, request: UploadRequest) -> None:
        session = async_get_clientsession(self.hass)
        async with session.request(
            request.method,
            request.url,
            json=request.json,
            headers={"User-Agent": request.user_agent},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as resp:
            body = (await resp.text(errors="replace")).strip()
            self.last_response = body[:200] or f"HTTP {resp.status}"
            if resp.status >= 400:
                raise UploadError(f"HTTP {resp.status}: {body[:120]}")
            if request.check == "wu_success" and "success" not in body.lower():
                raise UploadError(body[:120] or "empty response")
            if request.check == "body_200" and body != "200":
                raise UploadError(f"code {body[:40] or resp.status}")
            if request.check == "no_error" and any(
                word in body.lower() for word in ("error", "fehler", "invalid", "wrong", "fail")
            ):
                raise UploadError(body[:120])
            if request.check == "status_204" and resp.status != 204:
                raise UploadError(f"HTTP {resp.status}: {body[:120]}")

    async def _send_cwop(self, request: CwopPacket) -> None:
        """APRS-IS: banner, login, one packet, disconnect."""
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(
                request.host, request.port, happy_eyeballs_delay=0.25
            ),
            timeout=REQUEST_TIMEOUT,
        )
        try:
            await asyncio.wait_for(reader.readline(), timeout=REQUEST_TIMEOUT)
            writer.write(f"{request.login}\r\n".encode("ascii"))
            await asyncio.wait_for(writer.drain(), timeout=REQUEST_TIMEOUT)
            ack = await asyncio.wait_for(reader.readline(), timeout=REQUEST_TIMEOUT)
            writer.write(f"{request.packet}\r\n".encode("ascii"))
            await asyncio.wait_for(writer.drain(), timeout=REQUEST_TIMEOUT)
            self.last_response = (
                f"{ack.decode(errors='replace').strip()[:80]} | {request.redacted}"
            )
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    def _succeeded(self) -> None:
        if self.consecutive_failures >= FAILURES_BEFORE_ISSUE:
            _LOGGER.info("%s upload works again", self.log_name)
        self.status = STATUS_OK
        self.last_success = dt_util.utcnow()
        self.last_error = None
        self.consecutive_failures = 0
        self.uploads_today += 1
        ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)

    def _failed(self, message: str) -> None:
        self.status = STATUS_ERROR
        self.last_error = message
        self.consecutive_failures += 1
        _LOGGER.debug("%s upload failed: %s", self.log_name, message)
        if self.consecutive_failures == FAILURES_BEFORE_ISSUE:
            _LOGGER.warning(
                "%s upload has failed %s times in a row: %s",
                self.log_name,
                self.consecutive_failures,
                message,
            )
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="upload_failing",
                translation_placeholders={
                    "service": self.subentry.title,
                    "count": str(self.consecutive_failures),
                    "error": message,
                },
            )

    def diagnostics(self) -> dict[str, Any]:
        return {
            "service": self.service,
            "station_id_set": bool(self.subentry.data.get(CONF_STATION_ID)),
            "interval": self.subentry.data.get(CONF_INTERVAL),
            "enabled": self.enabled,
            "status": self.status,
            "last_attempt": self.last_attempt,
            "last_success": self.last_success,
            "last_error": self.last_error,
            "last_response": self.last_response,
            "consecutive_failures": self.consecutive_failures,
            "last_measurement": self.last_measurement.as_dict() if self.last_measurement else None,
            "gust_window": self.last_gust_window,
        }


class UploadError(Exception):
    """The service rejected the upload."""


def _strip_query(text: str) -> str:
    """Remove query strings (with credentials) from an error message."""
    out = []
    for word in text.split():
        out.append(word.split("?", 1)[0] + ("?…" if "?" in word else ""))
    return " ".join(out)
