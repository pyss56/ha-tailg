"""Small helpers for evolving, undocumented TAILG response schemas."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any


def walk_items(value: Any) -> Iterator[tuple[str, Any]]:
    """Yield every mapping key and value, including nested status sections."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item
            yield from walk_items(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk_items(item)


def first_value(data: dict[str, Any], names: tuple[str, ...]) -> Any | None:
    """Find the first non-container value with one of the requested keys."""
    normalized = {name.lower() for name in names}
    for key, value in walk_items(data):
        if key.lower() in normalized and not isinstance(value, (dict, list, tuple)):
            return value
    return None


def first_number(data: dict[str, Any], names: tuple[str, ...]) -> float | int | None:
    """Find a numeric response value without coercing arbitrary text."""
    value = first_value(data, names)
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return float(value) if "." in value else int(value)
        except ValueError:
            return None
    return None


def vehicle_name(data: dict[str, Any]) -> str:
    """Get a safe display name before the final model mapping is known."""
    value = first_value(data, ("carName", "bikeName", "vehicleName", "modelName", "name"))
    return str(value) if value else "TAILG vehicle"


def vehicle_identifier(data: dict[str, Any]) -> str:
    """Use an opaque vehicle identifier for the Home Assistant device registry."""
    value = first_value(data, ("carId", "carCode", "bikeId", "imei", "vin"))
    return str(value) if value else "active_vehicle"


def safe_status_attributes(data: dict[str, Any]) -> dict[str, Any]:
    """Return useful vehicle state without leaking cloud or device credentials."""
    allowed = (
        "online",
        "defenceStatus",
        "electricQuantity",
        "mileage",
        "maxMileage",
        "voltage",
        "gpsReportTime",
        "carLocationAddress",
        "location",
        "batteryChargeStatus",
        "isGps",
        "isCushionLock",
        "isNfc",
    )
    return {
        key: value
        for key in allowed
        if (value := first_value(data, (key,))) is not None
    }
