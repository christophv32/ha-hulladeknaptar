"""On if something is collected tomorrow and the bins are not out yet."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import WasteEntity
from .schedule import names


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([PutOutSensor(entry.runtime_data, entry, "ki_kell_tenni", "mdi:trash-can-clock-outline")])


class PutOutSensor(WasteEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        return bool(self.manager.tomorrow) and not self.manager.out

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"tipusok": self.manager.tomorrow, "szoveg": names(self.manager.tomorrow)}
