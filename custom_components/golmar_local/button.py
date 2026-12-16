"""Button: wake the monitor's video channel."""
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
    async_add_entities([GolmarWakeButton(entry.runtime_data, entry.entry_id)])


class GolmarWakeButton(GolmarEntity, ButtonEntity):
    """Ask the monitor to open its P2P video channel (for live view)."""

    _attr_translation_key = "wake"

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "wake")

    async def async_press(self) -> None:
        await self.coordinator.async_wake()
