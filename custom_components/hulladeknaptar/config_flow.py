"""Config flow: a provider with an online calendar, the PDF of the provider, or by hand."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector as sel
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MOVES, CONF_NOTIFY, CONF_PDF_DAYS, CONF_PLACE, CONF_PROVIDER, CONF_RULES, CONF_SOURCE, CONF_TIME, DEFAULT_TIME, DOMAIN, MANUAL,
    ONLINE, PDF,
)
from .manager import wanted_years
from .pdf import NotACalendar, read_pdf
from .providers import NETWORK_ERRORS, PROVIDERS, NotReadable, PlaceNotFound, async_ask, async_days, async_link, plain, read_towns
from .schedule import STEPS, TYPES, Days

_LOGGER = logging.getLogger(__name__)
_PDF_FIELD = vol.Required("fajl")
_PDF = {_PDF_FIELD: sel.FileSelector(sel.FileSelectorConfig(accept=".pdf,application/pdf"))}


def _choice(options: list[str], key: str | None = None, multiple: bool = False) -> sel.SelectSelector:
    config = sel.SelectSelectorConfig(options=options, multiple=multiple, mode=sel.SelectSelectorMode.DROPDOWN)
    if key:
        config["translation_key"] = key
    return sel.SelectSelector(config)


def _search(options: list[str]) -> sel.SelectSelector:
    """A list that can be searched by typing. (It accepts other texts too, see _match.)"""
    return sel.SelectSelector(sel.SelectSelectorConfig(options=options, custom_value=True, mode=sel.SelectSelectorMode.DROPDOWN))


def _match(typed: str, options: Iterable[str]) -> str | None:
    """The choice that was typed, even without the accents."""
    if typed in options:
        return typed
    same = [o for o in options if plain(o) == plain(typed)]
    return same[0] if len(same) == 1 else None


def _rule_schema(more: bool) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required("tipus", default="vegyes"): _choice(list(TYPES), "tipus"),
        vol.Required("elso", default=dt_util.now().date().isoformat()): sel.DateSelector(),
        vol.Required("gyakorisag", default="heti"): _choice(list(STEPS), "gyakorisag"),
        vol.Optional("utolso"): sel.DateSelector(),
    }
    if more:
        fields[vol.Required("meg_egy", default=False)] = sel.BooleanSelector()
    return vol.Schema(fields)


def _reminder_schema(hass: HomeAssistant, options: dict[str, Any]) -> vol.Schema:
    services = sorted(set(hass.services.async_services().get("notify", {})) - {"send_message", "persistent_notification", "notify"})
    chosen = options.get(CONF_NOTIFY, [])
    return vol.Schema(
        {
            vol.Required(CONF_TIME, default=options.get(CONF_TIME, DEFAULT_TIME)): sel.TimeSelector(),
            vol.Optional(CONF_NOTIFY, default=chosen): _choice(sorted({*services, *chosen}), multiple=True),
        }
    )


def _read_upload(hass: HomeAssistant, file_id: str) -> tuple[int, Days]:
    with process_uploaded_file(hass, file_id) as path:
        return read_pdf(path.read_bytes())


def _found(year: int, days: Days) -> dict[str, str]:
    """What was read from the PDF, for the user to compare with the original."""
    lines = []
    for kind in TYPES:
        if dates := days.get(kind):
            first = ", ".join(f"{date.fromisoformat(d):%m.%d.}" for d in dates[:6])
            lines.append(f"- **{TYPES[kind]}** ({len(dates)} nap): {first}{' …' if len(dates) > 6 else ''}")
    if "vegyes" not in days:
        lines.append("- ⚠️ **Vegyes**: nem találtam meg, utólag add hozzá a beállításoknál")
    elif len({date.fromisoformat(d).weekday() for d in days["vegyes"]}) > 1:
        lines.append("- ⚠️ **A vegyes hulladéknál több nap is szerepel.** Ha nálatok utcánként más, vedd fel inkább kézzel")
    return {"ev": str(year), "lista": "\n".join(lines)}


class WasteConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._towns: dict[str, str] = {}
        self._place: dict[str, str] = {}
        self._choices: list[str] = []
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}
        self._title = ""
        self._pdf: tuple[int, Days] | None = None
        self._link = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=[ONLINE, PDF, MANUAL])

    # ---- a provider with an online calendar

    async def async_step_online(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if not self._towns:
            self._towns = await self.hass.async_add_executor_job(read_towns)
        if user_input is not None:
            if town := _match(user_input["telepules"], self._towns):
                self._place = {"telepules": town}
                self._data = {CONF_SOURCE: ONLINE, CONF_PROVIDER: self._towns[town]}
                return await self._async_next()
            errors["telepules"] = "nincs_a_listan"
        known = (user_input or self._place).get("telepules")
        field = vol.Required("telepules", default=known) if known else vol.Required("telepules")
        return self.async_show_form(
            step_id="online", data_schema=vol.Schema({field: _search(list(self._towns))}), errors=errors,
            description_placeholders={"darab": str(len(self._towns))})

    async def _async_next(self) -> ConfigFlowResult:
        """The next question about the address, or the calendar if everything is known."""
        provider = self._data[CONF_PROVIDER]
        self._link = PROVIDERS[provider].site
        try:
            if question := await async_ask(self.hass, provider, self._place):
                field, self._choices = question
                if not self._choices:
                    raise PlaceNotFound(field)
                return self._async_question(field)
            years = await async_days(self.hass, provider, self._place, wanted_years(dt_util.now()))
        except NotReadable as err:
            self._link = err.link or self._link
            return self._async_otherwise("utcankent")
        except PlaceNotFound:
            return self._async_otherwise("nincs_naptar")
        except NETWORK_ERRORS:
            _LOGGER.debug("The calendar could not be downloaded", exc_info=True)
            return self._async_otherwise("nem_elerheto")
        if not years:
            return self._async_otherwise("nincs_naptar")
        await self.async_set_unique_id("-".join((provider, *self._place.values())))
        self._abort_if_unique_id_configured()
        self._data[CONF_PLACE] = self._place
        parts = [self._place["telepules"], self._place.get("utca"), self._place.get("hazszam")]
        street = " ".join(filter(None, parts[1:]))
        self._title = f"{parts[0]}, {street}" if street else parts[0]
        if not PROVIDERS[provider].pdf:
            return await self.async_step_emlekezteto()
        year = max(years)
        self._pdf = int(year), years[year]
        try:
            self._link = await async_link(self.hass, provider, self._place, int(year))
        except (PlaceNotFound, *NETWORK_ERRORS):
            pass
        return await self.async_step_ellenorzes()

    @callback
    def _async_otherwise(self, step: str) -> ConfigFlowResult:
        """The town is on the list, but it does not work: the other two ways are still there."""
        return self.async_show_menu(
            step_id=step, menu_options=[PDF, MANUAL, ONLINE], description_placeholders={"telepules": self._place["telepules"], "link": self._link})

    async def async_step_utcankent(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._async_otherwise("utcankent")

    async def async_step_nincs_naptar(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._async_otherwise("nincs_naptar")

    async def async_step_nem_elerheto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._async_otherwise("nem_elerheto")

    @callback
    def _async_question(self, field: str, error: bool = False) -> ConfigFlowResult:
        schema = vol.Schema({vol.Required(field): _choice(self._choices) if field == "korzet" else _search(self._choices)})
        return self.async_show_form(
            step_id=field, data_schema=schema, errors={field: "nincs_a_listan"} if error else {},
            description_placeholders={"hol": self._place.get("utca") or self._place["telepules"]})

    async def _async_answer(self, field: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        if user_input is None:
            return self._async_question(field)
        if not (chosen := _match(user_input[field], self._choices)):
            return self._async_question(field, True)
        self._place[field] = chosen
        return await self._async_next()

    async def async_step_kerulet(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_answer("kerulet", user_input)

    async def async_step_utca(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_answer("utca", user_input)

    async def async_step_korzet(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_answer("korzet", user_input)

    async def async_step_hazszam(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_answer("hazszam", user_input)

    async def async_step_ellenorzes(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The PDF of the provider has been read: is it right?"""
        if user_input is not None:
            return await self.async_step_emlekezteto()
        return self.async_show_form(
            step_id="ellenorzes", data_schema=vol.Schema({}), description_placeholders={**_found(*self._pdf), "link": self._link})

    # ---- PDF

    async def async_step_pdf(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            try:
                self._pdf = await self.hass.async_add_executor_job(_read_upload, self.hass, user_input["fajl"])
            except NotACalendar:
                errors["fajl"] = "nem_naptar"
            else:
                self._title = user_input["nev"].strip()
                self._data = {CONF_SOURCE: PDF}
                return await self.async_step_pdf_ellenorzes()
        name = vol.Required("nev", default=known) if (known := (user_input or {}).get("nev") or self._place.get("telepules")) else vol.Required("nev")
        return self.async_show_form(step_id="pdf", data_schema=vol.Schema({name: sel.TextSelector(), **_PDF}), errors=errors)

    async def async_step_pdf_ellenorzes(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        year, days = self._pdf
        if user_input is not None:
            self._options[CONF_PDF_DAYS] = {str(year): days}
            return await self.async_step_emlekezteto()
        return self.async_show_form(step_id="pdf_ellenorzes", data_schema=vol.Schema({}), description_placeholders=_found(year, days))

    # ---- by hand

    async def async_step_kezi(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._title = user_input["nev"].strip()
            self._data = {CONF_SOURCE: MANUAL}
            return await self.async_step_szabaly()
        name = vol.Required("nev", default=self._place["telepules"]) if self._place else vol.Required("nev")
        return self.async_show_form(step_id="kezi", data_schema=vol.Schema({name: sel.TextSelector()}))

    async def async_step_szabaly(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            more = user_input.pop("meg_egy")
            self._options.setdefault(CONF_RULES, []).append(user_input)
            if not more:
                return await self.async_step_emlekezteto()
        return self.async_show_form(
            step_id="szabaly", data_schema=_rule_schema(True), description_placeholders={"darab": str(len(self._options.get(CONF_RULES, ())))}
        )

    # ---- for all of them

    async def async_step_emlekezteto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=self._title, data=self._data, options={**self._options, **user_input})
        return self.async_show_form(step_id="emlekezteto", data_schema=_reminder_schema(self.hass, {}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return WasteOptionsFlow()


class WasteOptionsFlow(OptionsFlow):
    _pdf: tuple[int, Days] | None = None

    def _done(self, **changes: Any) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    def _list(self, key: str) -> list[dict[str, Any]]:
        return list(self.config_entry.options.get(key, ()))

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu = ["emlekezteto", "szabaly", "athelyezes"]
        if self.config_entry.data[CONF_SOURCE] == PDF:
            menu.insert(0, "pdf")
        if self._list(CONF_RULES) or self._list(CONF_MOVES):
            menu.append("torles")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_emlekezteto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._done(**{CONF_NOTIFY: [], **user_input})
        return self.async_show_form(step_id="emlekezteto", data_schema=_reminder_schema(self.hass, dict(self.config_entry.options)))

    async def async_step_szabaly(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._done(**{CONF_RULES: [*self._list(CONF_RULES), user_input]})
        return self.async_show_form(step_id="szabaly", data_schema=_rule_schema(False))

    async def async_step_athelyezes(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            moves = [m for m in self._list(CONF_MOVES) if m["regi"] != user_input["regi"]]
            return self._done(**{CONF_MOVES: [*moves, user_input]})
        schema = vol.Schema({vol.Required("regi"): sel.DateSelector(), vol.Optional("uj"): sel.DateSelector()})
        return self.async_show_form(step_id="athelyezes", data_schema=schema)

    async def async_step_torles(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        rules, moves = self._list(CONF_RULES), self._list(CONF_MOVES)
        if user_input is not None:
            gone = set(user_input["torlendo"])
            return self._done(**{
                CONF_RULES: [r for i, r in enumerate(rules) if f"r{i}" not in gone],
                CONF_MOVES: [m for i, m in enumerate(moves) if f"m{i}" not in gone],
            })
        often = {"heti": "hetente", "ketheti": "kéthetente", "haromheti": "háromhetente", "negyheti": "négyhetente", "egyszer": "egyszer"}
        options = [
            sel.SelectOptionDict(value=f"r{i}", label=f"{TYPES[r['tipus']]}, {often[r['gyakorisag']]}, {r['elso']}{' – ' + r['utolso'] if r.get('utolso') else ''}")
            for i, r in enumerate(rules)
        ] + [sel.SelectOptionDict(value=f"m{i}", label=f"{m['regi']} → {m.get('uj') or 'elmarad'}") for i, m in enumerate(moves)]
        schema = vol.Schema({vol.Required("torlendo", default=[]): sel.SelectSelector(
            sel.SelectSelectorConfig(options=options, multiple=True, mode=sel.SelectSelectorMode.LIST))})
        return self.async_show_form(step_id="torles", data_schema=schema)

    async def async_step_pdf(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            try:
                self._pdf = await self.hass.async_add_executor_job(_read_upload, self.hass, user_input["fajl"])
            except NotACalendar:
                errors["fajl"] = "nem_naptar"
            else:
                return await self.async_step_pdf_ellenorzes()
        return self.async_show_form(step_id="pdf", data_schema=vol.Schema(_PDF), errors=errors)

    async def async_step_pdf_ellenorzes(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        year, days = self._pdf
        if user_input is not None:
            now = dt_util.now().year
            kept = {y: d for y, d in self.config_entry.options.get(CONF_PDF_DAYS, {}).items() if int(y) >= now}
            return self._done(**{CONF_PDF_DAYS: {**kept, str(year): days}})
        return self.async_show_form(step_id="pdf_ellenorzes", data_schema=vol.Schema({}), description_placeholders=_found(year, days))
