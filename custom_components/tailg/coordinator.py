"""Coordinator for one shared TAILG cloud update."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers import aiohttp_client
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TailgApiError, TailgAuthError, TailgClient
from .const import CONF_PHONE_MODEL, CONF_TOKEN, DEFAULT_PHONE_MODEL, DEFAULT_SCAN_INTERVAL, DOMAIN


class TailgDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll the TAILG cloud once for all entities."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.client = TailgClient(
            aiohttp_client.async_get_clientsession(hass),
            entry.data[CONF_TOKEN],
            entry.data.get(CONF_PHONE_MODEL, DEFAULT_PHONE_MODEL),
        )
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.async_get_status()
        except TailgAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TailgApiError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:  # Keep unexpected cloud failures visible in HA.
            raise ConfigEntryError(str(err)) from err
