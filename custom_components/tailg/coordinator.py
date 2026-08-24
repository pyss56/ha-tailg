"""Coordinator for one shared TAILG cloud update."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryError
from homeassistant.helpers import aiohttp_client
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TailgApiError, TailgAuthError, TailgClient
from .const import CONF_PHONE_MODEL, CONF_TOKEN, DEFAULT_PHONE_MODEL, DEFAULT_SCAN_INTERVAL, DOMAIN
from .helpers import first_value

_LOGGER = logging.getLogger(__name__)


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
            status = await self.client.async_get_status()
        except TailgAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TailgApiError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:  # Keep unexpected cloud failures visible in HA.
            raise ConfigEntryError(str(err)) from err

        # This read-only endpoint is optional: not every vehicle/account has
        # current-month travel data, so it must not hide the base vehicle data.
        latest_record: dict[str, Any] = {}
        try:
            latest_record = await self.client.async_get_latest_record()
        except TailgApiError as err:
            _LOGGER.debug("TAILG current-month trip summary is unavailable: %s", err)

        monthly_travel: list[dict[str, Any]] = []
        frame = first_value(status, ("frame",))
        user_id = first_value(status, ("userId",))
        if isinstance(frame, str) and frame and user_id is not None:
            try:
                monthly_travel = await self.client.async_get_monthly_travel(
                    frame, str(user_id), date.today().strftime("%Y-%m")
                )
            except TailgApiError as err:
                _LOGGER.debug("TAILG monthly travel history is unavailable: %s", err)
        return {
            "status": status,
            "latest_record": latest_record,
            "monthly_travel": monthly_travel,
        }

    async def async_execute_command(self, command: str) -> None:
        """Execute a user-triggered remote action, then refresh state."""
        imei = first_value(self.data or {}, ("imei",))
        if not isinstance(imei, str) or not imei:
            raise UpdateFailed("TAILG did not provide an IMEI for remote control")
        try:
            await self.client.async_remote_command(command, imei)
        except TailgAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TailgApiError as err:
            raise UpdateFailed(str(err)) from err
        await self.async_request_refresh()
