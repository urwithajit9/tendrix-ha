"""Leak and lockout, from Heartwood's safety state as the hub serves it (APP-061)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import TendrixConfigEntry, TendrixCoordinator, TendrixEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TendrixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([Leak(coordinator), Lockout(coordinator)])


class _Safety(TendrixEntity, BinarySensorEntity):
    @property
    def _safety(self) -> dict | None:
        safety = self.coordinator.data["safety"]
        # `at` is null until the hub has heard from Heartwood: unknown, never "safe".
        return safety if safety.get("at") is not None else None


class Leak(_Safety):
    _attr_device_class = BinarySensorDeviceClass.MOISTURE
    _attr_name = "Leak"

    def __init__(self, coordinator: TendrixCoordinator) -> None:
        super().__init__(coordinator, "leak")

    @property
    def is_on(self) -> bool | None:
        if (s := self._safety) is None:
            return None
        lockout = s.get("locked_out") or {}
        return bool(s.get("wet_sensors")) or lockout.get("kind") == "leak"


class Lockout(_Safety):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_name = "Lockout"

    def __init__(self, coordinator: TendrixCoordinator) -> None:
        super().__init__(coordinator, "lockout")

    @property
    def is_on(self) -> bool | None:
        if (s := self._safety) is None:
            return None
        return s.get("locked_out") is not None
