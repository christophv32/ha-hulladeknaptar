"""The card gets on the list of dashboard resources, once."""
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hulladeknaptar import async_remove_entry
from custom_components.hulladeknaptar.card import async_add_card
from custom_components.hulladeknaptar.const import CARD_URL, DOMAIN, VERSION


async def _resources(hass):
    assert await async_setup_component(hass, "lovelace", {})
    return hass.data["lovelace"].resources


async def test_card_is_added_once(hass: HomeAssistant, hass_storage):
    # somebody else's card, and ours, added by hand and twice
    hass_storage["lovelace_resources"] = {"version": 1, "key": "lovelace_resources", "data": {"items": [
        {"id": "a", "type": "module", "url": "/hacsfiles/mas/mas.js"},
        {"id": "b", "type": "module", "url": CARD_URL},
        {"id": "c", "type": "module", "url": f"{CARD_URL}?v=0.0.1"},
    ]}}
    resources = await _resources(hass)
    for _ in range(2):
        await async_add_card(hass, CARD_URL, VERSION)
        assert [i["url"] for i in resources.async_items()] == ["/hacsfiles/mas/mas.js", f"{CARD_URL}?v={VERSION}"]


async def test_new_card_and_removal(hass: HomeAssistant):
    resources = await _resources(hass)
    await async_add_card(hass, CARD_URL, VERSION)
    assert [(i["type"], i["url"]) for i in resources.async_items()] == [("module", f"{CARD_URL}?v={VERSION}")]
    entry = MockConfigEntry(domain=DOMAIN)
    other = MockConfigEntry(domain=DOMAIN)
    other.add_to_hass(hass)
    await async_remove_entry(hass, entry)
    assert len(resources.async_items()) == 1  # another entry still needs it
    await hass.config_entries.async_remove(other.entry_id)
    assert resources.async_items() == []


async def test_yaml_resources(hass: HomeAssistant):
    assert await async_setup_component(hass, "lovelace", {"lovelace": {"mode": "yaml", "resources": []}})
    assert await async_setup_component(hass, "frontend", {})
    await async_add_card(hass, CARD_URL, VERSION)
    assert f"{CARD_URL}?v={VERSION}" in hass.data["frontend_extra_module_url"].urls
