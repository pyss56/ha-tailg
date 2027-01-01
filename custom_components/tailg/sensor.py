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
    gps_age_seconds,
    is_vehicle_online,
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
            TailgLatestTripMileageSensor(coordinator, entry),
            TailgLatestTripDurationSensor(coordinator, entry),
            TailgMonthlyTripMileageSensor(coordinator, entry),
            TailgGpsReportTimeSensor(coordinator, entry),
            TailgLatitudeSensor(coordinator, entry),
            TailgLongitudeSensor(coordinator, entry),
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
        # Coordinator data also contains the optional trip response, so the
        # active status object is nested below ``status``.  The cloud
        # ``online`` flag lags, so report the inferred reachable state.
        reachable = is_vehicle_online(self.coordinator.data)
        if reachable is None:
            return "unknown"
        return "online" if reachable else "offline"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Show only non-sensitive status values from the cloud response."""
        attributes = safe_status_attributes(self.coordinator.data)
        cloud_online = first_value(self.coordinator.data, ("online",))
        attributes["cloud_online"] = cloud_online if isinstance(cloud_online, bool) else None
        age = gps_age_seconds(self.coordinator.data)
        attributes["gps_age_minutes"] = round(age / 60, 1) if age is not None else None
        return attributes


# Voltage-to-SOC anchors measured on this 72 V pack (21S LiFePO4):
# - empty: the low-battery alarm sounds around 63.0 V resting (~3.0 V/cell).
# - full: a completed charge relaxes from ~73.6 V (CV tail while charging)
#   and ~68.8 V (first 30 min off the charger) down to a settled resting
#   plateau of ~67.0 V (~3.19 V/cell) over ~8 hours, measured 2027-01-02
#   morning after an overnight charge (67.1 V, acc=0, no riding).
# LiFePO4 has a flat discharge plateau, so mid-range readings are rough.
# The cloud electricQuantity field is a cached value from the last charge
# session (stayed at 100% all day while the pack was nearly empty), so it
# is only used when no voltage is available.
SOC_VOLT_EMPTY = 63.0
SOC_VOLT_FULL = 67.0


class TailgBatterySensor(TailgEntity, SensorEntity):
    """Battery state of charge estimated from the live pack voltage."""

    _attr_translation_key = "battery"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_battery"

    @property
    def native_value(self) -> float | int | None:
        voltage = first_number(self.coordinator.data, ("voltage",))
        if voltage is None:
            # No live telemetry: fall back to the cloud's cached percentage.
            return first_number(self.coordinator.data, ("electricQuantity",))
        span = SOC_VOLT_FULL - SOC_VOLT_EMPTY
        estimate = (float(voltage) - SOC_VOLT_EMPTY) / span * 100
        return round(max(0.0, min(100.0, estimate)))

    @property
    def extra_state_attributes(self) -> dict[str, str | float | None]:
        voltage = first_number(self.coordinator.data, ("voltage",))
        return {
            "battery_source": "voltage_estimate" if voltage is not None else "cloud_cache",
            "voltage_used": voltage,
            "voltage_empty_v": SOC_VOLT_EMPTY,
            "voltage_full_v": SOC_VOLT_FULL,
        }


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
        value = first_number(_latest_trip(self.coordinator.data), ("mileage",))
        return _meters_to_kilometers(value)


class TailgLatestTripDurationSensor(TailgEntity, SensorEntity):
    """Duration text for the latest trip in the current month."""

    _attr_translation_key = "latest_trip_duration"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latest_trip_duration"

    @property
    def native_value(self) -> str | None:
        latest = _latest_trip(self.coordinator.data)
        total_seconds = first_number(latest, ("totalTime",))
        hours = first_number(latest, ("hours",)) or 0
        minutes = first_number(latest, ("min", "minutes")) or 0
        seconds = first_number(latest, ("sec", "seconds")) or 0
        return _format_duration(total_seconds, hours, minutes, seconds)


class TailgMonthlyTripMileageSensor(TailgEntity, SensorEntity):
    """Current-month riding distance from the App's daily travel history."""

    _attr_translation_key = "monthly_trip_mileage"
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_monthly_trip_mileage"

    @property
    def native_value(self) -> float | int | None:
        records = self._records
        if not records:
            return None
        total_meters = sum(
            first_number(record, ("totalMileage",)) or 0 for record in records
        )
        return _meters_to_kilometers(total_meters)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose a compact per-day history without location points or IDs."""
        history: list[dict[str, Any]] = []
        total_seconds = 0
        for record in self._records:
            seconds = first_number(record, ("totalTime",)) or 0
            trips = _day_trips(record)
            total_seconds += int(seconds)
            history.append(
                {
                    "date": first_value(record, ("travelDate",)),
                    "trip_count": len(trips),
                    "distance_km": _meters_to_kilometers(
                        first_number(record, ("totalMileage",))
                    ),
                    "duration": _format_duration(
                        seconds,
                        first_number(record, ("hours",)) or 0,
                        first_number(record, ("min", "minutes")) or 0,
                        first_number(record, ("sec", "seconds")) or 0,
                    ),
                    "trips": trips,
                }
            )
        return {
            "riding_days": sum(
                bool(first_number(record, ("totalMileage",))) for record in self._records
            ),
            "total_duration": _format_duration(total_seconds, 0, 0, 0),
            "daily_history": history,
        }

    @property
    def _records(self) -> list[dict[str, Any]]:
        records = self.coordinator.data.get("monthly_travel", [])
        return records if isinstance(records, list) else []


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


class TailgLatitudeSensor(TailgEntity, SensorEntity):
    """Vehicle latitude as returned by the TAILG cloud."""

    _attr_translation_key = "latitude"
    _attr_icon = "mdi:latitude"
    _attr_native_unit_of_measurement = "°"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_latitude"

    @property
    def native_value(self) -> float | int | None:
        return _latitude(self.coordinator.data)


class TailgLongitudeSensor(TailgEntity, SensorEntity):
    """Vehicle longitude as returned by the TAILG cloud."""

    _attr_translation_key = "longitude"
    _attr_icon = "mdi:longitude"
    _attr_native_unit_of_measurement = "°"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_longitude"

    @property
    def native_value(self) -> float | int | None:
        return _longitude(self.coordinator.data)


def _meters_to_kilometers(value: float | int | None) -> float | None:
    """Convert the App travel API's meter fields to HA distance units."""
    if value is None:
        return None
    return round(float(value) / 1000, 3)


def _status(data: dict[str, Any]) -> dict[str, Any]:
    """Return the active vehicle object from coordinator data."""
    status = data.get("status", {})
    return status if isinstance(status, dict) else data


def _latitude(data: dict[str, Any]) -> float | int | None:
    """Read only valid geographic latitude values."""
    value = first_number(_status(data), ("latitude", "lat"))
    return value if value is not None and -90 <= value <= 90 else None


def _longitude(data: dict[str, Any]) -> float | int | None:
    """Read only valid geographic longitude values."""
    value = first_number(_status(data), ("longitude", "lng", "lon"))
    return value if value is not None and -180 <= value <= 180 else None


def _format_duration(
    total_seconds: float | int | None,
    hours: float | int,
    minutes: float | int,
    seconds: float | int,
) -> str | None:
    """Format App travel duration, whose ``totalTime`` is in seconds."""
    if total_seconds is not None:
        remaining = int(total_seconds)
        hours, remaining = divmod(remaining, 3600)
        minutes, seconds = divmod(remaining, 60)
    if not (hours or minutes or seconds):
        return None
    parts: list[str] = []
    if hours:
        parts.append(f"{int(hours)}时")
    if minutes or hours:
        parts.append(f"{int(minutes)}分")
    parts.append(f"{int(seconds)}秒")
    return "".join(parts)


def _latest_trip(data: dict[str, Any]) -> dict[str, Any]:
    """Use the dedicated summary, or recover it from the monthly history."""
    summary = data.get("latest_record", {})
    if isinstance(summary, dict) and first_number(summary, ("mileage",)) is not None:
        return summary

    candidates: list[tuple[str, dict[str, Any]]] = []
    monthly = data.get("monthly_travel", [])
    if not isinstance(monthly, list):
        return {}
    for day in monthly:
        if not isinstance(day, dict):
            continue
        day_key = str(first_value(day, ("travelDate",)) or "")
        trip_records = day.get("deviceTravelDtoList", [])
        if isinstance(trip_records, list):
            for trip in trip_records:
                if isinstance(trip, dict):
                    timestamp = str(first_value(trip, ("endTime", "startTime")) or "")
                    candidates.append((f"{day_key}{timestamp}", trip))
        elif first_number(day, ("totalMileage",)) is not None:
            candidates.append((day_key, day))
    return max(candidates, default=("", {}), key=lambda item: item[0])[1]


def _day_trips(day: dict[str, Any]) -> list[dict[str, Any]]:
    """Make the App's per-trip rows safe and convenient for the chart card."""
    raw_trips = day.get("deviceTravelDtoList", [])
    if not isinstance(raw_trips, list):
        return []
    trips: list[dict[str, Any]] = []
    for trip in raw_trips:
        if not isinstance(trip, dict):
            continue
        meters = first_number(trip, ("mileage",))
        duration_seconds = first_number(trip, ("totalTime",))
        hours = first_number(trip, ("hours",)) or 0
        minutes = first_number(trip, ("min", "minutes")) or 0
        seconds = first_number(trip, ("sec", "seconds")) or 0
        if duration_seconds is None:
            duration_seconds = int(hours * 3600 + minutes * 60 + seconds)
        distance_km = _meters_to_kilometers(meters)
        average_speed = None
        if distance_km is not None and duration_seconds:
            average_speed = round(distance_km / (float(duration_seconds) / 3600), 1)
        trips.append(
            {
                "start_time": first_value(trip, ("startTime",)),
                "end_time": first_value(trip, ("endTime",)),
                "distance_km": distance_km,
                "duration": _format_duration(duration_seconds, hours, minutes, seconds),
                "average_speed_kmh": average_speed,
            }
        )
    return trips
