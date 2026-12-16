"""Base entity for the Golmar Local integration."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import GolmarLocalCoordinator


class GolmarEntity(CoordinatorEntity[GolmarLocalCoordinator]):
    """Common base: groups every entity under one device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GolmarLocalCoordinator, entry_id: str, key: str) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        devid = (coordinator.data or {}).get("devid") or None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Golmar videoportero",
            manufacturer=MANUFACTURER,
            model=MODEL,
            serial_number=devid,
        )
