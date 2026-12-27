"""Switch platform for FHEM integration."""

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_DEVICES, CONF_EXCLUDED_READINGS, DEFAULT_DEVICES, DOMAIN
from .coordinator import FhemCoordinator
from .entity import FhemEntity

_LOGGER = logging.getLogger(__name__)

# Binary readings and the (on, off) values that mean on/off for each.
SWITCH_READINGS = {
    "onOff": ("on", "off"),
    "openClosed": ("open", "closed"),
    "lockedUnlocked": ("locked", "unlocked"),
    "activeInactive": ("active", "inactive"),
}


def _parse_device_filter(devices_str: str) -> set[str] | None:
    """Parse device filter string. Returns None for all devices."""
    if devices_str == DEFAULT_DEVICES or not devices_str:
        return None
    return {d.strip() for d in devices_str.split(",") if d.strip()}


def _parse_excluded_readings(readings_str: str) -> set[str]:
    """Parse excluded readings string."""
    if not readings_str:
        return set()
    return {r.strip() for r in readings_str.split(",") if r.strip()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up FHEM switch entities from a config entry."""
    coordinator: FhemCoordinator = hass.data[DOMAIN][entry.entry_id]
    config = {**entry.data, **entry.options}

    device_filter = _parse_device_filter(config.get(CONF_DEVICES, DEFAULT_DEVICES))
    excluded_readings = _parse_excluded_readings(
        config.get(CONF_EXCLUDED_READINGS, "")
    )

    entities = []
    for device_name in coordinator.data:
        if device_filter is not None and device_name not in device_filter:
            continue
        for reading_name in coordinator.data[device_name].get("readings", {}):
            if reading_name not in SWITCH_READINGS or reading_name in excluded_readings:
                continue
            entities.append(FhemSwitch(coordinator, device_name, reading_name))
    async_add_entities(entities)


class FhemSwitch(FhemEntity, SwitchEntity):
    """A switch backed by a FHEM on/off reading."""

    def __init__(
        self, coordinator: FhemCoordinator, device_name: str, reading_name: str
    ):
        super().__init__(coordinator, device_name)
        self._reading_name = reading_name
        self._on_value, self._off_value = SWITCH_READINGS[reading_name]
        self._attr_unique_id = f"{device_name}_{reading_name}_switch"
        self._attr_name = reading_name

    @property
    def is_on(self) -> bool:
        readings = self.coordinator.data.get(self._device_name, {}).get("readings", {})
        return readings.get(self._reading_name) == self._on_value

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.api.set_value(
            self._device_name, f"{self._reading_name} {self._on_value}"
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.api.set_value(
            self._device_name, f"{self._reading_name} {self._off_value}"
        )
        await self.coordinator.async_request_refresh()