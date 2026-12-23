"""Hulladéknaptár: which bin has to be put out, and when."""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.typing import ConfigType

from .card import async_add_card, async_remove_card
from .const import CARD_URL, DOMAIN, SERVICE_OUT, VERSION
from .manager import WasteManager

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the bundled card and register the action."""
    card = Path(__file__).parent / "frontend" / "hulladeknaptar-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), True)])

    async def out(call: ServiceCall) -> None:
        wanted = call.data.get("azonosito")
        entries = [
            e for e in hass.config_entries.async_entries(DOMAIN)
            if e.state is ConfigEntryState.LOADED and wanted in (None, e.entry_id)
        ]
        if not entries:
            raise ServiceValidationError("Nincs ilyen hulladéknaptár.")
        for entry in entries:
            entry.runtime_data.async_out(call.data["kint"])

    schema = vol.Schema({vol.Optional("azonosito"): cv.string, vol.Optional("kint", default=True): cv.boolean})
    hass.services.async_register(DOMAIN, SERVICE_OUT, out, schema)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await async_add_card(hass, CARD_URL, VERSION)
    manager = WasteManager(hass, entry)
    await manager.async_start()
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Deleted by the user: the card goes with the last entry."""
    await WasteManager(hass, entry).async_forget()
    for key in ("hely", "lejar"):
        ir.async_delete_issue(hass, DOMAIN, f"{key}_{entry.entry_id}")
    if not any(e.entry_id != entry.entry_id for e in hass.config_entries.async_entries(DOMAIN)):
        await async_remove_card(hass, CARD_URL)


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
