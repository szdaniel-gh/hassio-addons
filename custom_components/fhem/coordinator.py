"""Data update coordinator for FHEM."""

import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import FhemApi
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class FhemCoordinator(DataUpdateCoordinator[dict]):
    """Poll FHEM devices and cache their readings."""

    def __init__(self, hass: HomeAssistant, api: FhemApi, scan_interval: int):
        super().__init__(
            hass,
            _LOGGER,
            name="fhem",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.api = api

    async def _async_update_data(self) -> dict:
        """Fetch device list and readings from FHEM."""
        try:
            devices = await self.api.list_devices()
            data = {}
            for dev in devices:
                name = dev.get("NAME", "")
                if not name:
                    continue
                readings = await self.api.get_readings(name)
                data[name] = {"info": dev, "readings": readings}
            return data
        except Exception as err:
            raise UpdateFailed(f"Error fetching FHEM data: {err}") from err