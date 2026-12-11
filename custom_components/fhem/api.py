"""FHEM HTTP API client."""

import logging
from urllib.parse import quote

import aiohttp

from .const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME

_LOGGER = logging.getLogger(__name__)


class FhemApi:
    """Async client for FHEM HTTP API."""

    def __init__(self, host: str, port: int, username: str, password: str):
        self._host = host
        self._port = port
        self._auth = aiohttp.BasicAuth(username, password) if username else None
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(auth=self._auth)
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _url(self, cmd: str) -> str:
        return f"http://{self._host}:{self._port}/fhem?cmd={quote(cmd)}&XHR=1"

    async def _request(self, cmd: str) -> dict | list:
        session = await self._get_session()
        url = self._url(cmd)
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def list_devices(self) -> list[dict]:
        """Return all defined FHEM devices."""
        result = await self._request("list D")
        return result if isinstance(result, list) else []

    async def get_readings(self, device: str) -> dict:
        """Return readings for a device as JSON."""
        result = await self._request(f"get {device} JSON")
        return result if isinstance(result, dict) else {}

    async def set_value(self, device: str, command: str) -> dict:
        """Send a set command to a device."""
        result = await self._request(f"set {device} {command}")
        return result if isinstance(result, dict) else {}

    @classmethod
    async def create_from_config(cls, config: dict) -> "FhemApi":
        return cls(
            host=config[CONF_HOST],
            port=config.get(CONF_PORT, 8083),
            username=config.get(CONF_USERNAME, ""),
            password=config.get(CONF_PASSWORD, ""),
        )