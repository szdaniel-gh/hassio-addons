"""Sensor platform for FHEM integration."""

import logging

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfRatio,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_DEVICES, CONF_EXCLUDED_READINGS, DEFAULT_DEVICES, DOMAIN
from .coordinator import FhemCoordinator
from .entity import FhemEntity

_LOGGER = logging.getLogger(__name__)

SKIP_READINGS = {"state", "eventCount", "saveState", "readingsGroup"}

# Exact reading names (matched case-insensitively) with their HA device class
# and native unit. Temperature readings are in Celsius, RSSI in dBm.
SENSOR_CLASSES: dict[str, tuple[SensorDeviceClass, str]] = {
    "temperature": (SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS),
    "desiredtemperature": (SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS),
    "rssi": (SensorDeviceClass.SIGNAL_STRENGTH, SIGNAL_STRENGTH_DECIBELS_MILLIWATT),
}

# Type-specific readings, keyed by (device TYPE, reading name). MAX only
# reports a binary battery flag, mapped to sentinel percentages.
TYPE_SENSOR_CLASSES: dict[tuple[str, str], tuple[SensorDeviceClass, str]] = {
    ("MAX", "battery"): (SensorDeviceClass.BATTERY, UnitOfRatio.PERCENTAGE),
    ("MAX", "batterystate"): (SensorDeviceClass.BATTERY, UnitOfRatio.PERCENTAGE),
}
_BATTERY_VALUES = {"ok": 100.0, "low": 10.0}


def _classify(
    reading_name: str, device_type: str = ""
) -> tuple[SensorDeviceClass, str] | None:
    """Return (device class, unit) for a known reading, else None."""
    return TYPE_SENSOR_CLASSES.get(
        (device_type.upper(), reading_name.lower())
    ) or SENSOR_CLASSES.get(reading_name.lower())


def _parse_battery(value) -> float | None:
    """Map a MAX battery flag ('ok'/'low') to a sentinel percentage."""
    if value is None:
        return None
    return _BATTERY_VALUES.get(str(value).strip().lower())


def _parse_number(value) -> float | None:
    """Parse the leading numeric token of a reading value, e.g. '21.5 C'."""
    if value is None:
        return None
    try:
        return float(str(value).split()[0])
    except (IndexError, ValueError):
        return None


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
    """Set up FHEM sensor entities from a config entry."""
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
            if reading_name in SKIP_READINGS or reading_name in excluded_readings:
                continue
            entities.append(
                FhemSensor(
                    coordinator,
                    device_name,
                    reading_name,
                    coordinator.data[device_name].get("info", {}).get("TYPE", ""),
                )
            )
    async_add_entities(entities)


class FhemSensor(FhemEntity, SensorEntity):
    """A sensor backed by a FHEM reading."""

    def __init__(
        self,
        coordinator: FhemCoordinator,
        device_name: str,
        reading_name: str,
        device_type: str = "",
    ):
        super().__init__(coordinator, device_name)
        self._reading_name = reading_name
        self._device_type = device_type
        self._attr_unique_id = f"{device_name}_{reading_name}"
        self._attr_name = reading_name
        classified = _classify(reading_name, device_type)
        if classified is not None:
            self._attr_device_class, self._attr_native_unit_of_measurement = classified

    @property
    def native_value(self):
        readings = self.coordinator.data.get(self._device_name, {}).get("readings", {})
        value = readings.get(self._reading_name)
        classified = _classify(self._reading_name, self._device_type)
        if classified is None:
            return value
        if classified[0] == SensorDeviceClass.BATTERY:
            return _parse_battery(value)
        return _parse_number(value)