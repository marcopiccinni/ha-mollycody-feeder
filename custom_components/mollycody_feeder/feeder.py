"""Feeder logic: datapoints of the M&C Smart Feeder 6L Camera.

Datapoints found with the v0.1 explorer (local protocol 3.4):
  101..134  camera settings (handled by the official Tuya integration)
  201       portions of the last feed; writing N is expected to feed N portions
  202       maximum portions (10)
  206       feed report, 0xSSPPRR: SS = source (0 schedule, 3 button),
            PP = portions, RR = result (0 = ok)
  207       meal plan (encoded, read-only here)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import asyncio
import time
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .explorer import FeederExplorer

DP_FEED = "201"
DP_MAX_PORTIONS = "202"
DP_FEED_REPORT = "206"
DP_MEAL_PLAN = "207"

DEFAULT_MAX_PORTIONS = 10
FEED_SOURCES = {0: "schedule", 3: "button"}
# Any other source code is a remote command (Home Assistant or an app).
SOURCE_REMOTE = "remote"
SOURCE_HOME_ASSISTANT = "home_assistant"
SOURCE_OPTIONS = ["schedule", "button", SOURCE_HOME_ASSISTANT, SOURCE_REMOTE]
# A remote feed reported within this time after our command came from HA.
HA_COMMAND_WINDOW = 90.0
# Wait this long for the local connection before failing a feed request.
FEED_WAIT_CONNECTION = 30.0
# Local and cloud deliver the same report: ignore duplicates within this window.
DUPLICATE_WINDOW = 10.0
FULL_STATUS_MIN_KEYS = 4


@dataclass
class FeedReport:
    """A decoded DP 206 value."""

    raw: int
    source_code: int
    portions: int
    result: int

    @property
    def source(self) -> str:
        return FEED_SOURCES.get(self.source_code, SOURCE_REMOTE)


def decode_feed_report(value: Any) -> FeedReport | None:
    """Decode DP 206 (0xSSPPRR)."""
    try:
        raw = int(value)
    except (TypeError, ValueError):
        return None
    if raw < 0:
        return None
    return FeedReport(
        raw=raw,
        source_code=(raw >> 16) & 0xFF,
        portions=(raw >> 8) & 0xFF,
        result=raw & 0xFF,
    )


class Feeder:
    """High level feeder state built on top of the explorer."""

    def __init__(self, hass: HomeAssistant, explorer: FeederExplorer) -> None:
        self.hass = hass
        self.explorer = explorer
        self.last_feed: datetime | None = None
        self.last_report: FeedReport | None = None
        self.last_source: str | None = None
        self._last_command: float | None = None
        self.portions_setting = 1
        self._feed_listeners: set[Callable[[FeedReport], None]] = set()
        self._last_event_key: tuple[int, float] | None = None
        explorer.report_hooks.append(self._on_report)

    # ------------------------------------------------------------------ state
    @property
    def max_portions(self) -> int:
        value = self.explorer.local_dps.get(DP_MAX_PORTIONS)
        if isinstance(value, int) and 1 <= value <= 50:
            return value
        return DEFAULT_MAX_PORTIONS

    @property
    def current_report(self) -> FeedReport | None:
        """Last known feed report (latest DP 206 value)."""
        value = self.explorer.local_dps.get(DP_FEED_REPORT)
        if value is None:
            value = self.explorer.cloud_dps.get(DP_FEED_REPORT)
        return decode_feed_report(value)

    @property
    def current_source(self) -> str | None:
        """Source of the last meal, recognising feeds sent by Home Assistant."""
        report = self.current_report
        if report is None:
            return None
        if self.last_report is not None and self.last_report.raw == report.raw and self.last_source:
            return self.last_source
        return report.source

    @property
    def meal_plan_raw(self) -> Any:
        return self.explorer.local_dps.get(DP_MEAL_PLAN)

    @property
    def available(self) -> bool:
        return self.explorer.local_connected

    def feed(self, portions: int) -> int:
        """Dispense ``portions`` portions (local DP 201)."""
        local = self._local
        if local is None or not self.explorer.local_connected:
            raise RuntimeError(
                f"connessione locale al feeder non attiva: {self.explorer.local_error}"
            )
        portions = max(1, min(int(portions), self.max_portions))
        self._last_command = time.monotonic()
        local.set_dp(int(DP_FEED), portions)
        return portions

    async def async_feed(self, portions: int) -> int:
        """Feed, waiting a little for the local connection if it is reconnecting."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + FEED_WAIT_CONNECTION
        while not self.available and self._local is not None and loop.time() < deadline:
            await asyncio.sleep(0.5)
        return self.feed(portions)

    _local: Any = None

    def attach_local(self, local: Any) -> None:
        self._local = local

    # ------------------------------------------------------------------ events
    @callback
    def add_feed_listener(self, listener: Callable[[FeedReport], None]) -> CALLBACK_TYPE:
        self._feed_listeners.add(listener)

        @callback
        def _remove() -> None:
            self._feed_listeners.discard(listener)

        return _remove

    def _on_report(self, _source: str, dps: dict[str, Any]) -> None:
        """Runs in the local or MQTT thread."""
        # A real feed is pushed as a small update (201/206); full status
        # dumps (startup, periodic refresh) contain every DP and are not feeds.
        if DP_FEED_REPORT not in dps or len(dps) > FULL_STATUS_MIN_KEYS:
            return
        report = decode_feed_report(dps[DP_FEED_REPORT])
        if report is None:
            return
        now = time.monotonic()
        if (
            self._last_event_key is not None
            and self._last_event_key[0] == report.raw
            and now - self._last_event_key[1] < DUPLICATE_WINDOW
        ):
            return
        self._last_event_key = (report.raw, now)
        self.hass.loop.call_soon_threadsafe(self._fire_feed, report)

    @callback
    def _fire_feed(self, report: FeedReport) -> None:
        source = report.source
        if (
            source == SOURCE_REMOTE
            and self._last_command is not None
            and time.monotonic() - self._last_command < HA_COMMAND_WINDOW
        ):
            source = SOURCE_HOME_ASSISTANT
            self._last_command = None
        self.last_source = source
        self.last_report = report
        self.last_feed = dt_util.utcnow()
        for listener in list(self._feed_listeners):
            listener(report)
        self.explorer.notify()
