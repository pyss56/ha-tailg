"""TAILG Smart integration setup."""

from __future__ import annotations

from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er

from .api import TailgApiError
from .const import DOMAIN, PLATFORMS
from .coordinator import TailgDataUpdateCoordinator


FRONTEND_REGISTERED = f"{DOMAIN}_frontend_registered"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve bundled frontend resources once, even before a config entry exists."""
    if hass.data.get(FRONTEND_REGISTERED):
        return
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/api/tailg/static",
                str(Path(__file__).parent / "frontend"),
                cache_headers=False,
            )
        ]
    )
    hass.data[FRONTEND_REGISTERED] = True


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the bundled history chart and captcha helper resources."""
    await async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up TAILG Smart from a config entry."""
    # ``maxMileage`` is estimated range on this vehicle, not an odometer.
    # Remove the erroneous entity created by versions 0.2.0–0.2.2.
    entity_registry = er.async_get(hass)
    legacy_entity_id = entity_registry.async_get_entity_id(
        "sensor", "tailg", f"{entry.entry_id}_total_mileage"
    )
    if legacy_entity_id:
        entity_registry.async_remove(legacy_entity_id)

    coordinator = TailgDataUpdateCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except TailgApiError as err:
        raise ConfigEntryNotReady(str(err)) from err

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload TAILG Smart."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
