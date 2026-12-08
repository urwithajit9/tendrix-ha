"""A client for a Tendrix hub's local API (`/local/v1`, HUB-060..063).

The hub's certificate is self-signed, so there is no CA to check it against.
It is pinned instead: a different certificate means a different hub (hub-api
serve.rs), and the bearer token is never sent to it.
"""

from __future__ import annotations

import re
from json import loads as json_loads
from typing import Any

import aiohttp
from yarl import URL

TIMEOUT = aiohttp.ClientTimeout(total=15)


class TendrixError(Exception):
    """Anything that went wrong talking to the hub."""


class TendrixConnectionError(TendrixError):
    """The hub could not be reached."""


class TendrixFingerprintError(TendrixError):
    """The hub presented a certificate other than the pinned one."""


class TendrixAuthError(TendrixError):
    """The hub refused the token (HUB-061)."""


class TendrixRequestError(TendrixError):
    """The hub answered with a problem document (400, 404, ...)."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def parse_fingerprint(text: str) -> bytes:
    """SHA-256 of the hub's DER certificate, from hex with or without colons.

    Accepts what `openssl x509 -fingerprint -sha256` prints, prefix included.
    """
    text = text.strip().split("=")[-1]
    hexd = re.sub(r"[\s:]", "", text)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", hexd):
        raise ValueError("expected a SHA-256 fingerprint: 64 hex digits")
    return bytes.fromhex(hexd)


class TendrixApi:
    """One hub, one site, one token."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        site: str,
        token: str,
        fingerprint: str,
    ) -> None:
        self._session = session
        self._base = URL.build(scheme="https", host=host, port=port, path="/local/v1")
        self._site = site
        self._headers = {"Authorization": f"Bearer {token}"}
        # aiohttp skips CA validation and compares the peer certificate's SHA-256 instead.
        self._ssl = aiohttp.Fingerprint(parse_fingerprint(fingerprint))

    async def _request(self, method: str, path: str, json: Any = None) -> Any:
        try:
            async with self._session.request(
                method,
                self._base.joinpath(path.lstrip("/"), encoded=False),
                headers=self._headers,
                json=json,
                ssl=self._ssl,
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 401:
                    raise TendrixAuthError
                text = await resp.text()
                body = json_loads(text) if text else None
                if resp.status >= 400:
                    detail = (body or {}).get("detail") or (body or {}).get("title") or resp.reason
                    raise TendrixRequestError(str(detail), resp.status)
                return body
        except aiohttp.ServerFingerprintMismatch as err:
            raise TendrixFingerprintError from err
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise TendrixConnectionError(str(err)) from err

    async def site(self) -> dict[str, Any]:
        """The whole site: zones, devices and Heartwood's safety state."""
        return await self._request("GET", f"sites/{self._site}")

    async def water_now(self, zone: int, duration_s: int) -> dict[str, Any]:
        """Ask for a manual run. The hub queues it for Cambium, and Heartwood decides (SAF-033)."""
        return await self._request(
            "POST", f"sites/{self._site}/zones/{zone}/water", json={"duration_s": duration_s}
        )
