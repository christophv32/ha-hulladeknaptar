"""Puts the bundled card on the list of dashboard resources.

``add_extra_js_url`` alone is not enough: the browser shows its stored copy of the main page
first, so a new card (or a new version of it) would only turn up after the second refresh.
The list of resources is always asked from Home Assistant.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
_LOCK = "christophv32_card_lock"  # shared by the integrations that have this file


def _path(item: dict[str, Any]) -> str:
    return str(item.get("url", "")).split("?")[0]


async def _resources(hass: HomeAssistant) -> Any:
    """The editable list of resources, or None if it is kept in YAML."""
    lovelace = hass.data.get("lovelace")
    resources = lovelace.get("resources") if isinstance(lovelace, dict) else getattr(lovelace, "resources", None)
    if resources is None or not hasattr(resources, "async_create_item"):
        return None
    await resources.async_get_info()  # loads the list: it must not be written before that
    return resources


async def async_add_card(hass: HomeAssistant, path: str, version: str) -> None:
    """Add the card, or refresh the version in its address. Entries made by hand are used too."""
    url = f"{path}?v={version}"
    async with hass.data.setdefault(_LOCK, asyncio.Lock()):
        try:
            if (resources := await _resources(hass)) is not None:
                ours = [item for item in resources.async_items() if _path(item) == path]
                if not ours:
                    await resources.async_create_item({"res_type": "module", "url": url})
                elif ours[0]["url"] != url:
                    await resources.async_update_item(ours[0]["id"], {"res_type": "module", "url": url})
                for item in ours[1:]:
                    await resources.async_delete_item(item["id"])
                return
        except Exception:  # noqa: BLE001 - the integration has to work without its card, too
            _LOGGER.warning("The card could not be added to the dashboard resources", exc_info=True)
    add_extra_js_url(hass, url)


async def async_remove_card(hass: HomeAssistant, path: str) -> None:
    async with hass.data.setdefault(_LOCK, asyncio.Lock()):
        try:
            if (resources := await _resources(hass)) is not None:
                for item in [i for i in resources.async_items() if _path(i) == path]:
                    await resources.async_delete_item(item["id"])
        except Exception:  # noqa: BLE001
            _LOGGER.warning("The card could not be removed from the dashboard resources", exc_info=True)
