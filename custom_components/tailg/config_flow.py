"""UI configuration for TAILG Smart."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import async_register_frontend
from .api import TailgApiError, TailgAuthError, TailgClient
from .const import (
    CONF_CAPTCHA_PASS_TOKEN,
    CONF_MAC_CODE,
    CONF_PHONE,
    CONF_PHONE_MODEL,
    CONF_SMS_CODE,
    CONF_TOKEN,
    DEFAULT_PHONE_MODEL,
    DOMAIN,
)


class TailgConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure TAILG by exchanging an SMS code for Authorization."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Use an existing Authorization or request an SMS code from TAILG."""
        # The captcha helper page lives under /api/tailg/static and must be
        # reachable before this config entry exists.
        await async_register_frontend(self.hass)
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input.get(CONF_TOKEN, "").strip()
            phone = user_input.get(CONF_PHONE, "").strip()
            phone_model = user_input[CONF_PHONE_MODEL].strip() or DEFAULT_PHONE_MODEL

            if token:
                client = TailgClient(
                    async_get_clientsession(self.hass), token, phone_model
                )
                try:
                    status = await client.async_get_status()
                except TailgAuthError:
                    errors["base"] = "invalid_auth"
                except TailgApiError:
                    errors["base"] = "cannot_connect"
                else:
                    # A manually supplied token is an intentional alternative
                    # to SMS login. It is never used in a title or log.
                    unique_source = phone or token
                    await self.async_set_unique_id(
                        hashlib.sha256(unique_source.encode()).hexdigest()[:16]
                    )
                    self._abort_if_unique_id_configured()
                    title = str(
                        status.get("carName")
                        or status.get("bikeName")
                        or "TAILG Smart"
                    )
                    data = {CONF_TOKEN: token, CONF_PHONE_MODEL: phone_model}
                    if phone:
                        data[CONF_PHONE] = phone
                    return self.async_create_entry(title=title, data=data)
            elif not phone:
                errors[CONF_PHONE] = "invalid_phone"
            else:
                client = TailgClient(async_get_clientsession(self.hass))
                raw_captcha = user_input.get(CONF_CAPTCHA_PASS_TOKEN, "").strip()
                captcha_pass_token = ""
                if raw_captcha:
                    try:
                        captcha_pass_token = await _resolve_captcha_pass_token(
                            client, raw_captcha
                        )
                    except TailgApiError:
                        errors[CONF_CAPTCHA_PASS_TOKEN] = "invalid_captcha"
                if not errors:
                    try:
                        await client.async_request_login_code(
                            phone, captcha_pass_token
                        )
                    except TailgApiError as err:
                        errors["base"] = (
                            "captcha_required"
                            if str(err) == "captcha_required"
                            else "cannot_connect"
                        )
                    else:
                        self._pending = {
                            CONF_PHONE: phone,
                            CONF_PHONE_MODEL: phone_model,
                            CONF_MAC_CODE: _mac_code_for_phone(phone),
                        }
                        return await self.async_step_sms_code()

        schema = vol.Schema(
            {
                vol.Optional(CONF_TOKEN, default=""): str,
                vol.Optional(CONF_PHONE, default=""): str,
                vol.Optional(CONF_CAPTCHA_PASS_TOKEN, default=""): str,
                vol.Optional(CONF_PHONE_MODEL, default=DEFAULT_PHONE_MODEL): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_sms_code(self, user_input: dict[str, Any] | None = None):
        """Exchange a user-entered SMS code for an App authorization."""
        errors: dict[str, str] = {}
        if user_input is not None:
            sms_code = user_input[CONF_SMS_CODE].strip()
            if not sms_code:
                errors[CONF_SMS_CODE] = "invalid_auth"
            else:
                client = TailgClient(
                    async_get_clientsession(self.hass),
                    phone_model=self._pending[CONF_PHONE_MODEL],
                )
                try:
                    token = await client.async_login(
                        self._pending[CONF_PHONE],
                        sms_code,
                        self._pending[CONF_MAC_CODE],
                    )
                    status = await client.async_get_status()
                except TailgAuthError:
                    errors["base"] = "invalid_auth"
                except TailgApiError:
                    errors["base"] = "cannot_connect"
                else:
                    # Keep the session in the config entry, but never use it as
                    # an identity or put it in a title, unique ID, or log.
                    await self.async_set_unique_id(
                        hashlib.sha256(self._pending[CONF_PHONE].encode()).hexdigest()[:16]
                    )
                    self._abort_if_unique_id_configured()
                    title = str(
                        status.get("carName")
                        or status.get("bikeName")
                        or "TAILG Smart"
                    )
                    return self.async_create_entry(
                        title=title,
                        data={**self._pending, CONF_TOKEN: token},
                    )

        return self.async_show_form(
            step_id="sms_code",
            data_schema=vol.Schema({vol.Required(CONF_SMS_CODE): str}),
            errors=errors,
        )


async def _resolve_captcha_pass_token(client: TailgClient, raw: str) -> str:
    """Turn ``ticket|randstr`` / JSON slider output into a pass token.

    A value that is not in either combined format is assumed to already be a
    captchaPassToken issued by the official flow.
    """
    ticket = ""
    randstr = ""
    if raw.startswith("{"):
        try:
            payload = json.loads(raw)
        except ValueError as err:
            raise TailgApiError("Invalid slider result") from err
        if isinstance(payload, dict):
            ticket = str(payload.get("ticket") or "").strip()
            randstr = str(payload.get("randstr") or "").strip()
    elif "|" in raw:
        ticket, _, randstr = raw.partition("|")
        ticket = ticket.strip()
        randstr = randstr.strip()
    else:
        return raw

    if not ticket or not randstr:
        raise TailgApiError("Incomplete slider result")
    return await client.async_verify_slider(ticket, randstr)


def _mac_code_for_phone(phone: str) -> str:
    """Create a stable, locally-administered identifier for this HA host."""
    raw = bytearray(uuid.uuid5(uuid.NAMESPACE_DNS, f"{DOMAIN}:{phone}").bytes[:6])
    raw[0] = (raw[0] & 0xFE) | 0x02
    return ":".join(f"{item:02X}" for item in raw)
