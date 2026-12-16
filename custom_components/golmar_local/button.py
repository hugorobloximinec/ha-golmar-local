"""Buttons: wake the video channel, and (if configured) open the door."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GolmarConfigEntry
from .entity import GolmarEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GolmarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = [GolmarWakeButton(coordinator, entry.entry_id)]
    # Only offer the door button when the add-on has a device password set
    # (otherwise /open can't work). It appears after enabling it + a reload.
    if (coordinator.data or {}).get("can_open"):
        entities.append(GolmarOpenButton(coordinator, entry.entry_id))
    async_add_entities(entities)


class GolmarWakeButton(GolmarEntity, ButtonEntity):
    """Ask the monitor to open its P2P video channel (for live view)."""

    _attr_translation_key = "wake"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "wake")

    async def async_press(self) -> None:
        await self.coordinator.async_wake()


class GolmarOpenButton(GolmarEntity, ButtonEntity):
    """Open the door (local unlock command sent to the monitor by the add-on)."""

    _attr_translation_key = "open_door"
    _attr_icon = "mdi:door-open"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "open_door")

    async def async_press(self) -> None:
        await self.coordinator.async_open()
