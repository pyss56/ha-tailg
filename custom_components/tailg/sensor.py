"""Sensor entities for TAILG Smart."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfElectricPotential, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import TailgDataUpdateCoordinator
from .helpers import (
    first_number,
    first_value,
    safe_status_attributes,
    vehicle_identifier,
    vehicle_name,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[TailgDataUpdateCoordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add TAILG status entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            TailgStatusSensor(coordinator, entry),
            TailgBatterySensor(coordinator, entry),
            TailgRangeSensor(coordinator, entry),
            TailgVoltageSensor(coordinator, entry),
            TailgTotalMileageSensor(coordinator, entry),
            TailgLatestTripMileageSensor(coordinator, entry),
            TailgLatestTripDurationSensor(coordinator, entry),
            TailgGpsReportTimeSensor(coordinator, entry),
        ]
    )


class TailgEntity(CoordinatorEntity[TailgDataUpdateCoordinator]):
    """Shared device metadata."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        data = self.coordinator.data
        return DeviceInfo(
            identifiers={("tailg", vehicle_identifier(data))},
            manufacturer="TAILG",
            name=vehicle_name(data),
            model=str(first_value(data, ("model", "modelName", "carType")) or "Smart vehicle"),
        )


class TailgStatusSensor(TailgEntity, SensorEntity):
    """Expose the unmodified active-vehicle state for initial schema discovery."""

    _attr_translation_key = "vehicle_status"
    _attr_icon = "mdi:moped-electric"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_status"

    @property
    def native_value(self) -> str:
        online = self.coordinator.data.get("online")
        if isinstance(online, bool):
            return "online" if online else "offline"
        return "unknown"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Show only non-sensitive status values from the cloud response."""
        return safe_status_attributes(self.coordinator.data)


class TailgBatterySensor(TailgEntity, SensorEntity):
    """Battery state of charge, where published by the vehicle module."""

    _attr_translation_key = "battery"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_battery"

    @property
    def native_value(self) -> float | int | None:
        return first_number(
            self.coordinator.data,
            ("electricQuantity",),
        )


class TailgRangeSensor(TailgEntity, SensorEntity):
    """Estimated remaining range, when published by the cloud."""

    _attr_translation_key = "range"
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_range"

    @property
    def native_value(self) -> float | int | None:
        return first_number(
            self.coordinator.data,
            ("mileage",),
        )


class TailgVoltageSensor(TailgEntity, SensorEntity):
    """Battery voltage reported by the vehicle's cloud module."""

    _attr_translation_key = "voltage"
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_device_class = SensorDeviceClass.VOLTAGE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_voltage"

    @property
    def native_value(self) -> float | int | None:
        return first_number(
            self.coordinator.data,
            ("voltage",),
        )


class TailgTotalMileageSensor(TailgEntity, SensorEntity):
    """Vehicle total/maximum mileage reported by the control service."""

    _attr_translation_key = "total_mileage"
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_total_mileage"

    @property
    def native_value(self) -> float | int | None:
        return first_number(self.coordinator.data, ("maxMileage",))


class TailgLatestTripMileageSensor(TailgEntity, SensorEntity):
    """Mileage for the latest trip in the current month."""

    _attr_translation_key = "latest_trip_mileage"
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latest_trip_mileage"

    @property
    def native_value(self) -> float | int | None:
        latest = self.coordinator.data.get("latest_record", {})
        return first_number(latest, ("mileage",)) if isinstance(latest, dict) else None


class TailgLatestTripDurationSensor(TailgEntity, SensorEntity):
    """Duration text for the latest trip in the current month."""

    _attr_translation_key = "latest_trip_duration"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latest_trip_duration"

    @property
    def native_value(self) -> str | None:
        latest = self.coordinator.data.get("latest_record", {})
        if not isinstance(latest, dict):
            return None
        value = first_value(latest, ("totalTime",))
        return str(value) if value is not None else None


class TailgGpsReportTimeSensor(TailgEntity, SensorEntity):
    """Last time the vehicle module reported a GPS record."""

    _attr_translation_key = "gps_report_time"
    _attr_icon = "mdi:crosshairs-gps"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_gps_report_time"

    @property
    def native_value(self) -> str | None:
        value = first_value(self.coordinator.data, ("gpsReportTime",))
        return str(value) if value is not None else None
