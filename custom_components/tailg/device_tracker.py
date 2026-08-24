"""Vehicle tracker for TAILG Smart."""

from __future__ import annotations

from homeassistant.components.device_tracker.config_entry import TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TailgDataUpdateCoordinator
from .helpers import first_number
from .sensor import TailgEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[TailgDataUpdateCoordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the active vehicle tracker."""
    async_add_entities([TailgVehicleTracker(entry.runtime_data, entry)])


class TailgVehicleTracker(TailgEntity, TrackerEntity):
    """Report the last cloud-provided position without any control actions."""

    _attr_translation_key = "location"
    _attr_icon = "mdi:map-marker"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_location"

    @property
    def latitude(self) -> float | int | None:
        return first_number(self.coordinator.data, ("latitude", "lat"))

    @property
    def longitude(self) -> float | int | None:
        return first_number(self.coordinator.data, ("longitude", "lng", "lon"))

    @property
    def battery_level(self) -> int | None:
        value = first_number(
            self.coordinator.data,
            ("batteryPercent", "batteryPower", "electricity", "soc"),
        )
        return int(value) if value is not None else None

    @property
    def location_accuracy(self) -> int | None:
        value = first_number(self.coordinator.data, ("accuracy", "gpsAccuracy"))
        return int(value) if value is not None else None
