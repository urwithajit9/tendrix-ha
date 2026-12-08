"""Pairing: host, site, token and the pinned certificate fingerprint (APP-060, HUB-060, HUB-061)."""

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tendrix.api import (
    TendrixAuthError,
    TendrixConnectionError,
    TendrixFingerprintError,
    TendrixRequestError,
)
from custom_components.tendrix.const import DOMAIN

from .conftest import CONFIG, PORT, SITE, SITE_BODY

SITE_CALL = "custom_components.tendrix.config_flow.TendrixApi.site"


async def _start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_a_good_pairing_creates_an_entry_keyed_by_site(hass):
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    with (
        patch(SITE_CALL, return_value=SITE_BODY),
        patch("custom_components.tendrix.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], CONFIG)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["result"].unique_id == SITE
    assert result["data"]["fingerprint"] == "ab" * 32  # stored normalised


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (TendrixAuthError(), "invalid_auth"),
        (TendrixFingerprintError(), "fingerprint_mismatch"),
        (TendrixConnectionError(), "cannot_connect"),
        (TendrixRequestError("site \"x\" not found", 404), "wrong_site"),
    ],
)
async def test_failures_are_named_and_create_nothing(hass, error, key):
    result = await _start(hass)
    with patch(SITE_CALL, side_effect=error):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], CONFIG)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_a_malformed_fingerprint_is_refused_before_connecting(hass):
    result = await _start(hass)
    with patch(SITE_CALL) as site:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**CONFIG, "fingerprint": "not-a-fingerprint"}
        )
    assert result["errors"] == {"fingerprint": "invalid_fingerprint"}
    site.assert_not_called()


async def test_the_same_hub_cannot_be_added_twice(hass):
    MockConfigEntry(domain=DOMAIN, data=CONFIG, unique_id=SITE).add_to_hass(hass)
    result = await _start(hass)
    with patch(SITE_CALL, return_value=SITE_BODY):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], CONFIG)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


# ---- APP-060: discovery over mDNS (hub-api advertises `_tendrix._tcp`) ------

from ipaddress import ip_address

from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo


def _discovered(site: str | None = SITE, addr: str = "192.168.1.10") -> ZeroconfServiceInfo:
    props = {"api": "local/v1"} | ({"site": site} if site else {})
    return ZeroconfServiceInfo(
        ip_address=ip_address(addr),
        ip_addresses=[ip_address(addr)],
        port=PORT,
        hostname=f"{site}.local.",
        type="_tendrix._tcp.local.",
        name=f"{site}._tendrix._tcp.local.",
        properties=props,
    )


async def _discover(hass, info):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=info
    )


async def test_a_discovered_hub_needs_only_the_token_and_the_pin(hass):
    result = await _discover(hass, _discovered())
    assert result["type"] is FlowResultType.FORM
    suggested = {
        str(k): k.description.get("suggested_value")
        for k in result["data_schema"].schema
        if k.description
    }
    assert suggested["host"] == "192.168.1.10"
    assert suggested["port"] == PORT
    assert suggested["site"] == SITE
    # The pin is never taken from the network: mDNS is exactly what anyone
    # on the LAN can answer (SEC-002), so the person still types it.
    assert suggested.get("fingerprint") is None

    with (
        patch(SITE_CALL, return_value=SITE_BODY),
        patch("custom_components.tendrix.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONFIG | {"host": "192.168.1.10"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["host"] == "192.168.1.10"


async def test_a_known_hub_found_at_a_new_address_is_updated_not_added(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=SITE, data=CONFIG | {"fingerprint": "ab" * 32})
    entry.add_to_hass(hass)
    with patch("custom_components.tendrix.async_setup_entry", return_value=True):
        result = await _discover(hass, _discovered(addr="192.168.1.77"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == "192.168.1.77"
    assert entry.data["fingerprint"] == "ab" * 32, "discovery must never touch the pin"


async def test_an_advertisement_without_a_site_is_ignored(hass):
    result = await _discover(hass, _discovered(site=None))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_tendrix_hub"
