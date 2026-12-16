"""Live video camera for the Golmar door station.

The add-on serves the monitor's H.264 live stream as MPEG-TS over HTTP (on
demand: it wakes the monitor and holds the single media slot only while viewed).
This entity points Home Assistant's stream component at that URL.
"""
from __future__ import annotations

from homeassistant.components.camera import Camera, CameraEntityFeature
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
    # Only offer the camera when the add-on can reach the monitor's stream
    # (needs a device password). It appears after enabling it + a reload.
    if (coordinator.data or {}).get("can_stream"):
        async_add_entities([GolmarCamera(coordinator, entry.entry_id)])


class GolmarCamera(GolmarEntity, Camera):
    """Live view of the door station (MPEG-TS over HTTP via the add-on)."""

    _attr_translation_key = "live"
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, coordinator, entry_id: str) -> None:
        GolmarEntity.__init__(self, coordinator, entry_id, "live")
        Camera.__init__(self)

    async def stream_source(self) -> str | None:
        return self.coordinator.stream_url

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Still image: reuse the last doorbell snapshot if the stream is idle."""
        if self.coordinator.snapshot:
            return self.coordinator.snapshot
        return await super().async_camera_image(width, height)
