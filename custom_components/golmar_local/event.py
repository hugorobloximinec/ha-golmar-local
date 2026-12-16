"""Event entity: the doorbell."""
from __future__ import annotations

from datetime import datetime

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GolmarConfigEntry
from .const import EVENT_RING
from .entity import GolmarEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GolmarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([GolmarDoorbellEvent(entry.runtime_data, entry.entry_id)])


class GolmarDoorbellEvent(GolmarEntity, EventEntity):
    """Fires when someone rings the door station."""

    _attr_translation_key = "doorbell"
    _attr_device_class = EventDeviceClass.DOORBELL
    _attr_event_types = [EVENT_RING]

    def __init__(self, coordinator, entry_id: str) -> None:
        super().__init__(coordinator, entry_id, "doorbell")
        self._seen_ts: datetime | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        ts = self.coordinator.ring_event_ts
        if ts is not None and ts != self._seen_ts:
            self._seen_ts = ts
            self._trigger_event(EVENT_RING)
        super()._handle_coordinator_update()
