"""The next collection, for all types together and one by one."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import WasteEntity
from .schedule import names

ICONS = {
    "vegyes": "mdi:trash-can", "szelektiv": "mdi:recycle", "zold": "mdi:leaf", "bio": "mdi:sprout", "fenyofa": "mdi:pine-tree", "papir": "mdi:newspaper-variant",
    "muanyag": "mdi:bottle-soda", "uveg": "mdi:bottle-wine", "konyhai": "mdi:food-apple", "lom": "mdi:sofa",
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    manager = entry.runtime_data
    async_add_entities([
        NextSensor(manager, entry, "kovetkezo", "mdi:trash-can-outline"),
        *(NextSensor(manager, entry, kind, ICONS[kind], kind) for kind in manager.kinds),
    ])


class NextSensor(WasteEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, manager, entry: ConfigEntry, key: str, icon: str, kind: str | None = None) -> None:
        super().__init__(manager, entry, key, icon)
        self.kind = kind

    @property
    def native_value(self) -> date | None:
        coming = self.manager.next(self.kind)
        return coming[0] if coming else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coming = self.manager.next(self.kind)
        out: dict[str, Any] = {"hany_nap": (coming[0] - dt_util.now().date()).days if coming else None}
        if self.kind is None:
            kinds = coming[1] if coming else []
            out |= {
                "tipusok": kinds, "szoveg": names(kinds), "kint": self.manager.out,
                "naptar": self.manager.upcoming(60), "azonosito": self.manager.entry.entry_id,
            }
        return out
