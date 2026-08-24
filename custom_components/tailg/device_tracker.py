"""Vehicle tracker for TAILG Smart."""

from __future__ import annotations

from homeassistant.components.device_tracker.config_entry import TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TailgDataUpdateCoordinator
from .helpers import first_number, first_value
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
        return first_number(self._status, ("latitude", "lat"))

    @property
    def longitude(self) -> float | int | None:
        return first_number(self._status, ("longitude", "lng", "lon"))

    @property
    def battery_level(self) -> int | None:
        value = first_number(
            self._status,
            ("batteryPercent", "batteryPower", "electricity", "soc"),
        )
        return int(value) if value is not None else None

    @property
    def location_accuracy(self) -> int | None:
        value = first_number(self._status, ("accuracy", "gpsAccuracy"))
        return int(value) if value is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Expose only the cloud's location label and its report time."""
        attributes: dict[str, str] = {}
        for attribute, fields in (
            ("address", ("carLocationAddress", "location")),
            ("gps_report_time", ("gpsReportTime",)),
        ):
            value = first_value(self._status, fields)
            if value is not None:
                attributes[attribute] = str(value)
        return attributes

    @property
    def _status(self) -> dict[str, object]:
        status = self.coordinator.data.get("status", {})
        return status if isinstance(status, dict) else self.coordinator.data
