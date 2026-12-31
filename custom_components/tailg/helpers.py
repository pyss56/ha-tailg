"""Small helpers for evolving, undocumented TAILG response schemas."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

# A vehicle module that reported GPS within this window is still considered
# reachable; longer silence means the T-Box has most likely gone offline.
# While awake the module reports roughly once a minute, while it sleeps the
# gap stretches to tens of minutes.
GPS_FRESH_SECONDS = 300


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
        "acc",
        "defenceStatus",
        "muteStatus",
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


def gps_age_seconds(data: dict[str, Any]) -> int | None:
    """Return how many seconds ago the vehicle module last reported a fix."""
    value = first_value(data, ("gpsReportTime",))
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        reported = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if reported.tzinfo is None:
        reported = reported.replace(tzinfo=timezone.utc)
    return int((datetime.now(timezone.utc) - reported.astimezone(timezone.utc)).total_seconds())


def is_vehicle_online(data: dict[str, Any]) -> bool | None:
    """Infer whether the T-Box is actually reachable for remote commands.

    The cloud ``online`` flag lags behind reality: it stays ``true`` long after
    the module has dropped its MQTT session, while the control endpoints then
    reject commands with "当前车辆不在线". Power-on (``acc == 1``) or a fresh GPS
    report are the reliable signals that the module is awake.
    """
    online = first_value(data, ("online",))
    if online is False:
        return False
    acc = first_value(data, ("acc",))
    if acc in (1, "1", True):
        return True
    age = gps_age_seconds(data)
    if age is None:
        return bool(online) if isinstance(online, bool) else None
    return age <= GPS_FRESH_SECONDS
