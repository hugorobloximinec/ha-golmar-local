"""Binary sensor: doorbell call in progress."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GolmarConfigEntry
from .entity import GolmarEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GolmarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([GolmarCallBinarySensor(entry.runtime_data, entry.entry_id)])


class GolmarCallBinarySensor(GolmarEntity, BinarySensorEntity):
    """ON while a call is in progress."""

    _attr_translation_key = "call"
    _attr_device_class = BinarySensorDeviceClass.SOUND

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "call")

    @property
    def is_on(self) -> bool:
        return bool((self.coordinator.data or {}).get("ring"))
