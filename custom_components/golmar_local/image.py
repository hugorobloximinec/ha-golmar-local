"""Image entity: the last caller snapshot."""
from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GolmarConfigEntry
from .entity import GolmarEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GolmarConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([GolmarSnapshotImage(entry.runtime_data, entry.entry_id, hass)])


class GolmarSnapshotImage(GolmarEntity, ImageEntity):
    """The JPEG snapshot the monitor uploaded on the last call."""

    _attr_translation_key = "snapshot"
    _attr_content_type = "image/jpeg"

    def __init__(self, coordinator, entry_id: str, hass: HomeAssistant) -> None:
        GolmarEntity.__init__(self, coordinator, entry_id, "snapshot")
        ImageEntity.__init__(self, hass)
        self._attr_image_last_updated = coordinator.snapshot_ts

    @callback
    def _handle_coordinator_update(self) -> None:
        ts = self.coordinator.snapshot_ts
        if ts is not None and ts != self._attr_image_last_updated:
            self._attr_image_last_updated = ts
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        return self.coordinator.snapshot
