"""Base entity for FHEM integration."""

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FhemCoordinator


class FhemEntity(CoordinatorEntity[FhemCoordinator]):
    """Base class for all FHEM entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FhemCoordinator, device_name: str):
        super().__init__(coordinator)
        self._device_name = device_name

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._device_name)},
            "name": self._device_name,
            "manufacturer": "FHEM",
            "model": self.coordinator.data.get(self._device_name, {})
            .get("info", {})
            .get("TYPE", "Unknown"),
        }

    @property
    def available(self) -> bool:
        return self._device_name in self.coordinator.data