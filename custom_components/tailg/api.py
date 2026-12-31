"""Async client for the TAILG Smart cloud API.

The endpoints and headers in this module are derived from version 3.5.9 of the
official Android application. They are undocumented and can change at any time.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp

from .const import TAILG_API_URL


class TailgApiError(Exception):
    """Raised when the TAILG cloud does not return a usable response."""


class TailgAuthError(TailgApiError):
    """Raised when the saved App access token is no longer valid."""


class TailgClient:
    """Use the TAILG Smart cloud API without exposing its private fields."""

    def __init__(
        self, session: aiohttp.ClientSession, token: str = "", phone_model: str = ""
    ) -> None:
        self._session = session
        self._token = token
        self._phone_model = phone_model

    @property
    def _headers(self) -> dict[str, str]:
        headers = {
            "Forward-Service-Ip": "localhost",
            "language": "zh_CN",
            # TAILG's CloudWAF answers HTTP 418 with an HTML block page when
            # the User-Agent starts with "Python/" (aiohttp's default), so an
            # explicit App-style User-Agent is required to reach the API.
            "User-Agent": "okhttp/4.9.3",
        }
        if self._token:
            headers["Authorization"] = self._token
        return headers

    async def async_verify_slider(self, ticket: str, randstr: str) -> str:
        """Exchange a Tencent slider ticket for a one-time SMS pass token."""
        body, status, _ = await self._async_post(
            "app/captcha/slider/verify",
            json={"ticket": ticket, "randstr": randstr},
        )
        self._raise_for_response(body, status)
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict):
            raise TailgApiError("The TAILG cloud returned no slider result")
        passed = data.get("passed")
        pass_token = str(data.get("captchaPassToken") or "").strip()
        if not passed or not pass_token:
            raise TailgApiError(
                str(data.get("captchaMsg") or "The slider verification did not pass")
            )
        return pass_token

    async def async_request_login_code(
        self, phone: str, captcha_pass_token: str = ""
    ) -> None:
        """Ask TAILG to send a login SMS."""
        body, status, _ = await self._async_post(
            "app/sms/loginCode",
            params={"phone": phone, "captchaPassToken": captcha_pass_token},
        )
        self._raise_for_response(body, status, login_request=True)

    async def async_login(self, phone: str, sms_code: str, mac_code: str) -> str:
        """Exchange a TAILG SMS code for an Authorization value."""
        body, status, headers = await self._async_post(
            "app/login",
            json={
                "macCode": mac_code,
                "phone": phone,
                "smsCode": sms_code,
                "autoCompleteUserDetail": "true",
            },
        )
        self._raise_for_response(body, status, login_request=True)

        token = headers.get("Authorization") or headers.get("authorization")
        token = token or _find_token(body)
        if not isinstance(token, str) or not token.strip():
            raise TailgAuthError("The TAILG login response did not include Authorization")
        self._token = token.strip()
        return self._token

    async def _async_post(
        self,
        path: str,
        *,
        json: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
    ) -> tuple[Any, int, Mapping[str, str]]:
        """Make a cloud request and parse its response without logging it."""
        try:
            async with self._session.post(
                f"{TAILG_API_URL}{path}",
                headers=self._headers,
                json=json,
                params=params,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:
                body = await response.json(content_type=None)
                return body, response.status, response.headers
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise TailgApiError(f"Unable to contact the TAILG cloud: {err}") from err

    async def async_get_status(self) -> dict[str, Any]:
        """Return the active vehicle's central-control status."""
        body, status, _ = await self._async_post(
            "app/centralControl/carStatus", json={"phoneMode": self._phone_model}
        )
        self._raise_for_response(body, status)
        if not isinstance(body, dict):
            raise TailgApiError("The TAILG cloud returned a non-object response")

        data = body.get("data", body)
        if not isinstance(data, dict):
            raise TailgApiError("The TAILG cloud returned no vehicle status object")
        return data

    async def async_get_car_control_info(self) -> dict[str, Any]:
        """Return active vehicle metadata and its latest cloud location."""
        body, status, _ = await self._async_post(
            "app/centralControl/carStatus", json={"phoneMode": self._phone_model}
        )
        self._raise_for_response(body, status)
        return _response_data(body)

    async def async_get_latest_record(self) -> dict[str, Any]:
        """Return the official App's latest current-month trip summary."""
        body, status, _ = await self._async_post("app/carTravel/currentMonthLatestRecord")
        self._raise_for_response(body, status)
        data = body.get("data") if isinstance(body, dict) else None
        return data if isinstance(data, dict) else {}

    async def async_get_monthly_travel(
        self, frame: str, user_id: str, query_month: str
    ) -> list[dict[str, Any]]:
        """Return the official App's per-day travel summaries for one month."""
        body, status, _ = await self._async_post(
            "app/centralControl/deviceTravel",
            json={"queryMonth": query_month, "frame": frame, "uid": user_id},
        )
        self._raise_for_response(body, status)
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict)]

    async def async_remote_command(self, command: str, imei: str) -> None:
        """Submit one explicit remote command for the active vehicle."""
        paths = {
            "lock": "app/device/cmd/lock",
            "unlock": "app/device/cmd/unlock",
            "start": "app/device/cmd/start",
            "stop": "app/device/cmd/stop",
            "find": "app/device/cmd/search",
            "open_cushion": "app/device/cmd/openCushion",
        }
        try:
            path = paths[command]
        except KeyError as err:
            raise TailgApiError("Unsupported remote command") from err
        body, status, _ = await self._async_post(path, json={"imei": imei})
        self._raise_for_response(body, status)

    @staticmethod
    def _raise_for_response(body: Any, status: int, *, login_request: bool = False) -> None:
        """Turn HTTP and App errors into safe, user-facing integration errors."""
        if status in (401, 403):
            raise TailgAuthError("The TAILG cloud rejected the credentials")
        if not isinstance(body, dict):
            raise TailgApiError("The TAILG cloud returned a non-object response")

        if body.get("success") is False:
            message = body.get("msg") or body.get("message") or "request failed"
            message_lower = str(message).lower()
            if login_request and any(
                word in message_lower for word in ("captcha", "verify", "verification", "人机")
            ):
                raise TailgApiError("captcha_required")
            raise TailgAuthError(str(message))

        code = body.get("code")
        if code not in (None, 0, "0", 200, "200"):
            message = body.get("msg") or body.get("message") or str(code)
            message_text = str(message)
            message_lower = message_text.lower()
            if login_request and any(
                word in message_lower for word in ("captcha", "verify", "verification")
            ):
                raise TailgApiError("captcha_required")
            if any(
                word in message_lower for word in ("login", "token", "auth", "sms", "验证码")
            ):
                raise TailgAuthError(message_text)
            raise TailgApiError(message_text)


def _find_token(value: Any) -> str | None:
    """Find an explicitly named session token in a login response."""
    token_keys = {"authorization", "token", "access_token", "accessToken"}
    if isinstance(value, dict):
        for key, item in value.items():
            if key in token_keys and isinstance(item, str) and item.strip():
                return item
        for item in value.values():
            token = _find_token(item)
            if token:
                return token
    elif isinstance(value, list):
        for item in value:
            token = _find_token(item)
            if token:
                return token
    return None


def _response_data(body: Any) -> dict[str, Any]:
    """Extract the data object from a successful response."""
    if not isinstance(body, dict):
        raise TailgApiError("The TAILG cloud returned a non-object response")
    data = body.get("data", body)
    if not isinstance(data, dict):
        raise TailgApiError("The TAILG cloud returned no vehicle status object")
    return data
