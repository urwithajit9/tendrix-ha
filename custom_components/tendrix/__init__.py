"""Tendrix: a Home Assistant integration for a Tendrix hub's local API (PRD-023, APP-060..062)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import TendrixApi, TendrixError
from .const import CONF_FINGERPRINT, CONF_SITE, DOMAIN

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
# shortcut: polls GET /sites/{site}; hub-api serves no push stream yet, switch when it does.
SCAN_INTERVAL = timedelta(seconds=30)

_LOGGER = logging.getLogger(__name__)

type TendrixConfigEntry = ConfigEntry[TendrixCoordinator]


class TendrixCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches the whole site in one request, as the app does."""

    def __init__(self, hass: HomeAssistant, entry: TendrixConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.api = TendrixApi(
            async_get_clientsession(hass),
            entry.data[CONF_HOST],
            entry.data[CONF_PORT],
            entry.data[CONF_SITE],
            entry.data[CONF_TOKEN],
            entry.data[CONF_FINGERPRINT],
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.api.site()
        except TendrixError as err:
            raise UpdateFailed(f"Tendrix hub: {err!r}") from err


class TendrixEntity(CoordinatorEntity[TendrixCoordinator]):
    """Every entity belongs to the one device that is the site's hub."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TendrixCoordinator, key: str) -> None:
        super().__init__(coordinator)
        site = coordinator.data["id"]
        self._attr_unique_id = f"{site}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, site)},
            name=coordinator.data["name"],
            manufacturer="Tendrix",
            model="Grove Hub",
        )


async def async_setup_entry(hass: HomeAssistant, entry: TendrixConfigEntry) -> bool:
    coordinator = TendrixCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TendrixConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
