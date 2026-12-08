"""Zone moisture sensors, and the water-now action on them (APP-061)."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TendrixConfigEntry, TendrixCoordinator, TendrixEntity
from .api import TendrixError
from .const import WATER_MAX_S, WATER_MIN_S


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TendrixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    # shortcut: zones added on the hub later appear after the entry is reloaded.
    async_add_entities(ZoneMoisture(coordinator, z["id"]) for z in coordinator.data["zones"])

    # The only control this integration offers. The hub's /water route goes to
    # Cambium, which asks Heartwood; Heartwood applies every limit (SAF-033, HUB-081).
    entity_platform.async_get_current_platform().async_register_entity_service(
        "water_now",
        {vol.Required("duration_s"): vol.All(vol.Coerce(int), vol.Range(WATER_MIN_S, WATER_MAX_S))},
        "async_water_now",
    )


class ZoneMoisture(TendrixEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.MOISTURE
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: TendrixCoordinator, zone_id: int) -> None:
        super().__init__(coordinator, f"zone_{zone_id}_moisture")
        self._zone_id = zone_id
        self._attr_name = f"{self._zone['name']} moisture"

    @property
    def _zone(self) -> dict:
        return next(
            (z for z in self.coordinator.data["zones"] if z["id"] == self._zone_id), {"state": {}}
        )

    @property
    def available(self) -> bool:
        return super().available and "id" in self._zone

    @property
    def native_value(self) -> float | None:
        state = self._zone["state"]
        # DEC-011: an old reading is not shown as the current one.
        if state.get("moisture_stale", True):
            return None
        return state.get("moisture_pct")

    async def async_water_now(self, duration_s: int) -> None:
        try:
            await self.coordinator.api.water_now(self._zone_id, duration_s)
        except TendrixError as err:
            raise HomeAssistantError(f"The hub refused to water: {err}") from err
        await self.coordinator.async_request_refresh()
