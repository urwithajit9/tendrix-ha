"""Pairing with a hub: host, site, a token from `trowel pair`, and the certificate pin."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import (
    TendrixApi,
    TendrixAuthError,
    TendrixError,
    TendrixFingerprintError,
    TendrixRequestError,
    parse_fingerprint,
)
from .const import CONF_FINGERPRINT, CONF_SITE, DEFAULT_PORT, DOMAIN

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
        vol.Required(CONF_SITE): str,
        vol.Required(CONF_TOKEN): str,
        vol.Required(CONF_FINGERPRINT): str,
    }
)


class TendrixConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._discovered: dict[str, Any] = {}

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """APP-060: a hub advertising `_tendrix._tcp` (HUB-060).

        Only the address and site come from the network. The token and the
        certificate pin are still typed by the person: anyone on the LAN can
        answer mDNS, so nothing found there may be trusted (SEC-002).
        """
        site = discovery_info.properties.get("site")
        if not site:
            return self.async_abort(reason="not_tendrix_hub")
        host = str(discovery_info.ip_address)
        await self.async_set_unique_id(site)
        # A known hub that moved (DHCP) gets its address updated; nothing else.
        self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: discovery_info.port})
        self._discovered = {CONF_HOST: host, CONF_PORT: discovery_info.port, CONF_SITE: site}
        self.context["title_placeholders"] = {"name": site}
        return await self.async_step_user()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                fingerprint = parse_fingerprint(user_input[CONF_FINGERPRINT]).hex()
            except ValueError:
                errors[CONF_FINGERPRINT] = "invalid_fingerprint"
            else:
                data = {**user_input, CONF_FINGERPRINT: fingerprint}
                api = TendrixApi(
                    async_get_clientsession(self.hass),
                    data[CONF_HOST],
                    data[CONF_PORT],
                    data[CONF_SITE],
                    data[CONF_TOKEN],
                    fingerprint,
                )
                try:
                    site = await api.site()
                except TendrixAuthError:
                    errors["base"] = "invalid_auth"
                except TendrixFingerprintError:
                    errors["base"] = "fingerprint_mismatch"
                except TendrixRequestError as err:
                    errors["base"] = "wrong_site" if err.status == 404 else "cannot_connect"
                except TendrixError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(site["id"])
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=site["name"], data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or self._discovered),
            errors=errors,
        )
