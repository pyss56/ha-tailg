"""Binary sensors for TAILG Smart vehicle state."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TailgDataUpdateCoordinator
from .helpers import first_value, gps_age_seconds, is_vehicle_online
from .sensor import TailgEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[TailgDataUpdateCoordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the vehicle state binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            TailgPowerBinarySensor(coordinator, entry),
            TailgDefenceBinarySensor(coordinator, entry),
            TailgOnlineBinarySensor(coordinator, entry),
        ]
    )


def _flag(data: dict[str, Any], *names: str) -> bool | None:
    """Interpret the cloud's 0/1 (or boolean) flags as a tri-state."""
    value = first_value(data, names)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "on", "yes"):
            return True
        if text in ("0", "false", "off", "no"):
            return False
    return None


class TailgPowerBinarySensor(TailgEntity, BinarySensorEntity):
    """Whether the vehicle is powered on (ACC)."""

    _attr_translation_key = "power"
    _attr_device_class = BinarySensorDeviceClass.POWER
    _attr_icon = "mdi:power"

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_power"

    @property
    def is_on(self) -> bool | None:
        return _flag(self.coordinator.data, "acc")


class TailgDefenceBinarySensor(TailgEntity, BinarySensorEntity):
    """Whether the anti-theft alarm is armed (vehicle locked)."""

    _attr_translation_key = "defence"
    _attr_device_class = BinarySensorDeviceClass.LOCK

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_defence"

    @property
    def is_on(self) -> bool | None:
        return _flag(self.coordinator.data, "defenceStatus")


class TailgOnlineBinarySensor(TailgEntity, BinarySensorEntity):
    """Whether the vehicle module is awake enough to accept remote commands."""

    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: TailgDataUpdateCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_online"

    @property
    def is_on(self) -> bool | None:
        return is_vehicle_online(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        cloud_online = first_value(self.coordinator.data, ("online",))
        age = gps_age_seconds(self.coordinator.data)
        return {
            "cloud_online": cloud_online if isinstance(cloud_online, bool) else None,
            "acc": _flag(self.coordinator.data, "acc"),
            "gps_age_minutes": round(age / 60, 1) if age is not None else None,
        }
