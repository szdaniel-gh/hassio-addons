"""FHEM HTTP API client."""

import logging
import re
from urllib.parse import quote

import aiohttp

from .const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME

_LOGGER = logging.getLogger(__name__)

# Client connections shown by `list` under FHEMWEB, e.g. WEB_192.168.1.5_54321
_CLIENT_CONNECTION_RE = re.compile(r".*_\d+\.\d+\.\d+\.\d+_\d+$")


class FhemApi:
    """Async client for FHEM HTTP API.

    FHEM answers `cmd=` requests with plain text and requires the
    `fwcsrf` CSRF token (sent in the `X-FHEM-csrfToken` response header).
    """

    def __init__(self, host: str, port: int, username: str, password: str):
        self._host = host
        self._port = port
        self._auth = aiohttp.BasicAuth(username, password) if username else None
        self._session: aiohttp.ClientSession | None = None
        self._csrf_token: str | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(auth=self._auth)
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _get_csrf_token(self) -> str:
        """Fetch the CSRF token from the FHEMWEB response header."""
        if self._csrf_token is None:
            session = await self._get_session()
            async with session.get(
                f"http://{self._host}:{self._port}/fhem",
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                self._csrf_token = resp.headers.get("X-FHEM-csrfToken", "")
        return self._csrf_token

    def _url(self, cmd: str, token: str) -> str:
        url = f"http://{self._host}:{self._port}/fhem?cmd={quote(cmd)}&XHR=1"
        return f"{url}&fwcsrf={token}" if token else url

    async def _request(self, cmd: str) -> str:
        """Run a FHEM command, retrying once with a fresh CSRF token on 400."""
        session = await self._get_session()
        for attempt in range(2):
            token = await self._get_csrf_token()
            async with session.get(
                self._url(cmd, token), timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status == 400 and attempt == 0:
                    self._csrf_token = None
                    continue
                resp.raise_for_status()
                return await resp.text()
        return ""  # pragma: no cover - loop always returns or raises

    async def list_devices(self) -> list[dict]:
        """Return all defined FHEM devices as NAME/TYPE dicts."""
        return _parse_device_list(await self._request("list"))

    async def get_device(self, device: str) -> dict:
        """Return {'readings': ..., 'type': ...} for a device in one request."""
        text = await self._request(f"list {device}")
        return {"readings": _parse_readings(text), "type": _parse_device_type(text)}

    async def get_readings(self, device: str) -> dict:
        """Return readings for a device as a name -> value dict."""
        return (await self.get_device(device))["readings"]

    async def set_value(self, device: str, command: str) -> dict:
        """Send a set command to a device."""
        await self._request(f"set {device} {command}")
        return {}

    @classmethod
    async def create_from_config(cls, config: dict) -> "FhemApi":
        return cls(
            host=config[CONF_HOST],
            port=config.get(CONF_PORT, 8083),
            username=config.get(CONF_USERNAME, ""),
            password=config.get(CONF_PASSWORD, ""),
        )


def _parse_device_list(text: str) -> list[dict]:
    """Parse `list` output: devices grouped under their TYPE heading."""
    devices: list[dict] = []
    device_type = ""
    for line in text.splitlines():
        if not line.startswith(" ") and line.endswith(":"):
            device_type = line[:-1].strip()
        elif line.startswith("  ") and line.strip():
            name = line.split()[0]
            if not _CLIENT_CONNECTION_RE.match(name):
                devices.append({"NAME": name, "TYPE": device_type})
    return devices


def _parse_device_type(text: str) -> str:
    """Return the subtype from the Internals section, e.g. 'WallMountedThermostat'."""
    in_internals = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.endswith(":") and len(stripped.split()) == 1:
            in_internals = stripped[:-1] == "Internals"
            continue
        if in_internals and stripped.startswith("type "):
            return stripped.split(None, 1)[1].strip()
    return ""


def _parse_readings(text: str) -> dict:
    """Parse the READINGS section of `list <device>` output.

    Section headers are a single word ending in ':' (READINGS may be
    indented under Internals); reading lines are
    '<date> <time> <name> <value>'.
    """
    readings: dict[str, str] = {}
    in_readings = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.endswith(":") and len(stripped.split()) == 1:
            in_readings = stripped[:-1] == "READINGS"
            continue
        if in_readings:
            parts = line.split(None, 3)
            if len(parts) == 4:
                readings[parts[2]] = parts[3]
    return readings
