"""Explicit, opt-in remote-control buttons for TAILG vehicles."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import TailgDataUpdateCoordinator
from .helpers import first_value
from .sensor import TailgEntity

_COMMANDS = {
    "lock": ("lock", "mdi:lock"),
    "unlock": ("unlock", "mdi:lock-open-variant"),
    "start": ("start", "mdi:power"),
    "stop": ("stop", "mdi:power-off"),
    "find": ("find_vehicle", "mdi:map-marker-radius"),
    "open_cushion": ("open_cushion", "mdi:seat"),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[TailgDataUpdateCoordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the remote command buttons for this vehicle."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            TailgCommandButton(coordinator, entry, command, key, icon)
            for command, (key, icon) in _COMMANDS.items()
        ]
    )


class TailgCommandButton(TailgEntity, ButtonEntity):
    """A command performed only after an intentional Home Assistant press.

    Buttons are created enabled since 0.2.9; polling, refreshes and restarts
    never send commands, only an explicit press does.
    """

    _attr_entity_registry_enabled_default = True

    def __init__(
        self,
        coordinator: TailgDataUpdateCoordinator,
        entry: ConfigEntry,
        command: str,
        translation_key: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator, entry)
        self._command = command
        self._attr_translation_key = translation_key
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_command_{command}"

    @property
    def available(self) -> bool:
        return super().available and bool(first_value(self.coordinator.data or {}, ("imei",)))

    async def async_press(self) -> None:
        """Send the selected command to the TAILG cloud."""
        try:
            await self.coordinator.async_execute_command(self._command)
        except Exception as err:
            raise HomeAssistantError(str(err)) from err
