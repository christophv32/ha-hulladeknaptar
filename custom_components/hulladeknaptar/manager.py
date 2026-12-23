"""Keeps the collection days of one address, and reminds of them the evening before."""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_OUT, CONF_MOVES, CONF_NOTIFY, CONF_PDF_DAYS, CONF_PLACE, CONF_PROVIDER, CONF_RULES, CONF_SOURCE, CONF_TIME, DEFAULT_TIME,
    DOMAIN, EVENT_REMINDER, MANUAL, ONLINE,
)
from .providers import NETWORK_ERRORS, PROVIDERS, NotReadable, PlaceNotFound, async_days
from .schedule import Days, build, names

_LOGGER = logging.getLogger(__name__)
RUNS_OUT = timedelta(days=14)


def wanted_years(now: datetime) -> tuple[int, ...]:
    """The next calendar comes out in November or December."""
    return (now.year, now.year + 1) if now.month >= 11 else (now.year,)


class WasteManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass, self.entry = hass, entry
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._years: dict[str, Days] = {}  # what the provider has published
        self._out = ""  # the bins for this day are out already
        self._fetched = ""  # day of the last download
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[CALLBACK_TYPE] = []
        self.days: dict[date, list[str]] = {}

    async def async_start(self) -> None:
        saved = await self._store.async_load() or {}
        self._years, self._out, self._fetched = saved.get("evek", {}), saved.get("kint", ""), saved.get("mikor", "")
        if self._due() and not await self._async_update() and not self._years:
            raise ConfigEntryNotReady("A szolgáltató hulladéknaptára most nem érhető el.")
        self._refresh()
        minute = int(self.entry.entry_id[-4:], 36) % 60 if self.entry.entry_id[-4:].isalnum() else 17
        self._unsub.append(async_track_time_change(self.hass, self._async_daily, hour=4, minute=minute, second=20))
        self._unsub.append(async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=1))
        hour, minute, second = (int(x) for x in self.entry.options.get(CONF_TIME, DEFAULT_TIME).split(":"))
        self._unsub.append(async_track_time_change(self.hass, self._async_remind, hour=hour, minute=minute, second=second))
        self._unsub.append(self.hass.bus.async_listen("mobile_app_notification_action", self._phone_button))

    async def async_stop(self) -> None:
        while self._unsub:
            self._unsub.pop()()
        await self._store.async_save(self._state())  # it may be started again right away

    async def async_forget(self) -> None:
        await self._store.async_remove()

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    # ---- the days

    def _due(self) -> bool:
        """The provider is asked daily, or less often if it has only PDFs."""
        if self.entry.data[CONF_SOURCE] != ONLINE:
            return False
        if not self._fetched or not self._years:
            return True
        return (dt_util.now().date() - date.fromisoformat(self._fetched)).days >= PROVIDERS[self.entry.data[CONF_PROVIDER]].every

    async def _async_update(self) -> bool:
        now, data = dt_util.now(), self.entry.data
        try:
            years = await async_days(self.hass, data[CONF_PROVIDER], data[CONF_PLACE], wanted_years(now))
        except (PlaceNotFound, NotReadable) as err:
            # the days known so far may be wrong from now on
            _LOGGER.warning("%s cannot be found in the calendar of the provider: %r", self.entry.title, err)
            self._issue("hely", True)
            return bool(self._years)
        except NETWORK_ERRORS as err:  # the stored days are good until the next try
            _LOGGER.debug("The calendar could not be downloaded: %r", err)
            return False
        self._issue("hely", False)
        if years:
            self._years = {y: d for y, d in self._years.items() if int(y) >= now.year} | years
            self._fetched = now.date().isoformat()
            self._save()
        return bool(years)

    @callback
    def _refresh(self) -> None:
        now, options = dt_util.now(), self.entry.options
        days: Days = {}
        for year in (*self._years.values(), *options.get(CONF_PDF_DAYS, {}).values()):
            for kind, dates in year.items():
                days.setdefault(kind, []).extend(dates)
        self.days = build(days, options.get(CONF_RULES, ()), options.get(CONF_MOVES, ()), now.date())
        # the calendar of the next year has to be added (or is not published yet)
        published = [d for dates in days.values() for d in dates]
        soon = (now.date() + RUNS_OUT).isoformat()
        self._issue("lejar", self.entry.data[CONF_SOURCE] != MANUAL and (not published or max(published) < soon))
        for update in list(self._listeners):
            update()

    @callback
    def _issue(self, key: str, on: bool) -> None:
        issue_id = f"{key}_{self.entry.entry_id}"
        if on:
            ir.async_create_issue(
                self.hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                translation_key=f"{key}_{self.entry.data[CONF_SOURCE]}", translation_placeholders={"name": self.entry.title},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    @property
    def kinds(self) -> list[str]:
        return sorted({k for kinds in self.days.values() for k in kinds})

    def next(self, kind: str | None = None) -> tuple[date, list[str]] | None:
        today = dt_util.now().date()
        return next(((d, k) for d, k in self.days.items() if d >= today and (kind is None or kind in k)), None)

    def upcoming(self, count: int) -> list[dict[str, Any]]:
        today = dt_util.now().date()
        return [{"nap": d.isoformat(), "tipusok": k} for d, k in self.days.items() if d >= today][:count]

    @property
    def tomorrow(self) -> list[str]:
        return self.days.get(dt_util.now().date() + timedelta(days=1), [])

    # ---- the bins are out

    @property
    def out(self) -> bool:
        return bool((coming := self.next()) and self._out == coming[0].isoformat())

    @callback
    def async_out(self, out: bool = True) -> None:
        """Ticked off: no reminder this time."""
        coming = self.next()
        self._out = coming[0].isoformat() if out and coming else ""
        self._save()
        for update in list(self._listeners):
            update()

    @callback
    def _phone_button(self, event: Event) -> None:
        if event.data.get("action") == f"{ACTION_OUT}{self.entry.entry_id}":
            self.async_out()

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(self._state, 1)

    def _state(self) -> dict[str, Any]:
        return {"evek": self._years, "kint": self._out, "mikor": self._fetched}

    # ---- time

    async def _async_daily(self, now: datetime) -> None:
        if self._due():
            before = self.kinds
            await self._async_update()
            self._refresh()
            if set(self.kinds) - set(before):  # a new type needs a new sensor
                self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    @callback
    def _midnight(self, now: datetime) -> None:
        self._refresh()

    async def _async_remind(self, now: datetime) -> None:
        if not (kinds := self.tomorrow) or self.out:
            return
        day = dt_util.now().date() + timedelta(days=1)
        text = names(kinds)
        self.hass.bus.async_fire(
            EVENT_REMINDER, {"nap": day.isoformat(), "tipusok": kinds, "szoveg": text, "hely": self.entry.title, "azonosito": self.entry.entry_id}
        )
        for service in self.entry.options.get(CONF_NOTIFY, ()):
            message: dict[str, Any] = {"title": "🗑️ Holnap viszik a szemetet", "message": f"{text} – tedd ki még ma este!"}
            if service.startswith("mobile_app_"):
                message["data"] = {
                    "tag": f"{DOMAIN}-{self.entry.entry_id}",
                    "actions": [{"action": f"{ACTION_OUT}{self.entry.entry_id}", "title": "Kitettem ✓"}],
                }
            try:
                await self.hass.services.async_call("notify", service, message, blocking=True)
            except Exception as err:  # noqa: BLE001 - the other phones still have to get it
                _LOGGER.warning("The reminder could not be sent to notify.%s: %s", service, err)
