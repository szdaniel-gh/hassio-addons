"""Climate platform for FHEM integration.

One climate entity per WallMountedThermostat: it measures the room
temperature and controls the paired heating thermostats via its own
desiredTemperature. HeatingThermostats keep their plain sensors.
"""

import logging

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_DEVICES, CONF_EXCLUDED_READINGS, DEFAULT_DEVICES, DOMAIN
from .coordinator import FhemCoordinator
from .entity import FhemEntity

_LOGGER = logging.getLogger(__name__)

MIN_TEMP = 4.5
MAX_TEMP = 30.5
STEP = 0.5
# Used when switching to HEAT before any numeric setpoint was seen.
DEFAULT_TARGET = 21.0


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


def _parse_number(value) -> float | None:
    """Parse a numeric reading value, else None."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up climate entities for WallMountedThermostat devices."""
    coordinator: FhemCoordinator = hass.data[DOMAIN][entry.entry_id]
    config = {**entry.data, **entry.options}

    device_filter = _parse_device_filter(config.get(CONF_DEVICES, DEFAULT_DEVICES))
    excluded_readings = _parse_excluded_readings(
        config.get(CONF_EXCLUDED_READINGS, "")
    )

    entities = []
    for device_name, device in coordinator.data.items():
        if device_filter is not None and device_name not in device_filter:
            continue
        if device.get("type") != "WallMountedThermostat":
            continue
        readings = device.get("readings", {})
        if "desiredTemperature" not in readings or "desiredTemperature" in excluded_readings:
            continue
        entities.append(FhemClimate(coordinator, device_name))
    async_add_entities(entities)


class FhemClimate(FhemEntity, ClimateEntity):
    """A thermostat backed by a FHEM WallMountedThermostat."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT, HVACMode.AUTO]
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = STEP

    def __init__(self, coordinator: FhemCoordinator, device_name: str):
        super().__init__(coordinator, device_name)
        self._attr_unique_id = f"{device_name}_climate"
        self._attr_name = None
        self._last_target = DEFAULT_TARGET

    def _readings(self) -> dict:
        return self.coordinator.data.get(self._device_name, {}).get("readings", {})

    @property
    def current_temperature(self) -> float | None:
        return _parse_number(self._readings().get("temperature"))

    @property
    def target_temperature(self) -> float | None:
        value = _parse_number(self._readings().get("desiredTemperature"))
        if value is not None:
            self._last_target = value
        return value

    @property
    def hvac_mode(self) -> HVACMode:
        readings = self._readings()
        if readings.get("desiredTemperature") == "off":
            return HVACMode.OFF
        if readings.get("mode") == "auto":
            return HVACMode.AUTO
        return HVACMode.HEAT

    async def async_set_temperature(self, **kwargs) -> None:
        temperature = kwargs.get("temperature")
        if temperature is None or not MIN_TEMP <= temperature <= MAX_TEMP:
            _LOGGER.warning(
                "Ignoring invalid desiredTemperature %s for %s", temperature, self._device_name
            )
            return
        self._last_target = temperature
        await self._set_desired(f"{temperature:.1f}")

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self._set_desired("off")
        elif hvac_mode == HVACMode.AUTO:
            await self._set_desired("auto")
        elif hvac_mode == HVACMode.HEAT:
            # 'on' has no numeric target, so resend the last numeric one.
            await self._set_desired(f"{self.target_temperature or self._last_target:.1f}")

    async def _set_desired(self, value: str) -> None:
        await self.coordinator.api.set_value(
            self._device_name, f"desiredTemperature {value}"
        )
        await self.coordinator.async_request_refresh()
