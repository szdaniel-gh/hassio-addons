# Architecture
- Operating system: Home Assistant OS (HAOS) on Raspberry Pi, also compatible with HA Core
- Home Assistant: HAOS with add-on support; HA Core uses the integration only
- FHEM: runs as an HA add-on on HAOS; runs externally (native or Docker) on HA Core
- USB radio/transceiver: mapped to the FHEM add-on container via `devices` in config.yaml (HAOS); mapped to the external FHEM process manually (HA Core)

## Environment compatibility
- **HAOS:** add-on + integration; everything works out of the box (Supervisor handles USB mapping, data persistence, hostname resolution)
- **HA Core:** integration only; no Supervisor means no add-on system. FHEM must run externally. The integration's default host `fhem` does not resolve — users must set the actual FHEM address
- The integration code itself (`api.py`) is environment-agnostic: plain HTTP via aiohttp, no platform-specific APIs

# Task
- Create a Home Assistant compatible app for the FHEM solution
- FHEM Url: https://fhem.de/#Download
- Home Assistant App should be able to map USB connected device.

# Design Decisions

## Integration type: Custom component + HA add-on
- HAOS has a proper add-on system for running FHEM as a container
- The add-on (`fhem/`) runs the official FHEM Docker image with USB device support
- The custom integration (`custom_components/fhem/`) connects to the add-on's HTTP API
- Add-on hostname in HAOS is `fhem` (the add-on slug), accessible on port 8083

## Communication: FHEM HTTP API
- FHEM exposes `/fhem?cmd=<command>&XHR=1` for all operations, with optional basic auth
- `cmd=` requests require the `fwcsrf` CSRF token (taken from the `X-FHEM-csrfToken` response header); responses are plain text, not JSON, so `api.py` parses `list` and `list <device>` output textually
- Simple, well-documented, no additional dependencies beyond aiohttp

## Entity model: Auto-discovery
- Polls all FHEM devices on configurable interval (default 30s)
- Creates one sensor per reading per device
- Sensor device classes are assigned by exact (case-insensitive) reading name only: `temperature` and `desiredTemperature` get `SensorDeviceClass.TEMPERATURE` with native unit °C, `RSSI` gets `SensorDeviceClass.SIGNAL_STRENGTH` with native unit dBm; classified sensors return a parsed numeric value, all others return the raw FHEM string
- Type-specific classification: `battery` and `batteryState` get `SensorDeviceClass.BATTERY` with native unit % only for devices of TYPE `MAX` (which only reports a binary flag), mapping `ok` to 100 and `low` to 10; other types keep the raw string value
- Current HA API: `SensorDeviceClass` is imported from `homeassistant.components.sensor` (not `homeassistant.const`), and dBm is the `SIGNAL_STRENGTH_DECIBELS_MILLIWATT` constant from `homeassistant.const` — there is no `UnitOfSignalStrength` enum
- Creates switch entities for binary readings (onOff, openClosed, lockedUnlocked, activeInactive), each with its own on/off values (on/off, open/closed, locked/unlocked, active/inactive) used for both reading and `set` commands
- Creates one climate entity per WallMountedThermostat (subtype taken from the Internals `type` field in `list <device>` output): current temperature from `temperature`, target from `desiredTemperature`, modes off/heat/auto; setting temperature or mode sends `desiredTemperature` via the API. HEAT resends the last numeric target (fallback 21.0), since FHEM's `on` has no numeric target. HeatingThermostats keep plain sensors
- Device info derived from FHEM device TYPE attribute

## USB device mapping
- The FHEM add-on maps a specific USB serial device via the `devices` field in `config.yaml`
- Device path: `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0` (FTDI FT232R with serial A50285BI) on the host, mapped to `/dev/ttyUSB0` inside the container
- The host symlink is stable across USB port changes because it's based on the device serial number; the fixed container path keeps FHEM's device define stable regardless of host `ttyUSB` numbering
- `pre-start.sh` rewrites any stale by-id references in `fhem.cfg` (e.g. the `CUL868` define) to `/dev/ttyUSB0` on start
- `uart: true` in `config.yaml` grants the device-cgroup rule for `ttyUSB` (major 188); `usb: true` would only cover `/dev/bus/usb` (major 189)
- AppArmor stays enabled (default profile, no `apparmor: false` in `config.yaml`): opening via the by-id path failed with EACCES even at mode 777, but the fixed `/dev/ttyUSB0` path works under the default profile
- The decisive fix was mapping the host by-id device to `/dev/ttyUSB0` inside the container (add-on 1.2.8): opening via the by-id path kept failing with "Permission denied" even with `uart: true`, `apparmor: false`, and the `pre-start.sh` permission fixes all applied; the fixed `/dev/ttyUSB0` path works (confirmed on HAOS, 2026-12-27). `uart: true` is retained as the device-cgroup grant
- Only this specific device is accessible to the container (more secure than mapping all USB devices): the `devices` mapping is the only node present in the container, even though `uart: true` permits the whole `ttyUSB` class in the cgroup
- `pre-start.sh` makes the mapped device accessible to the unprivileged `fhem` user on start: it tries `chmod 666` first, but Supervisor bind-mounts the node read-only, so on failure it adds `fhem` to the node's group instead (the mapped node is not guaranteed to be group `dialout` inside the container, which otherwise causes "Permission denied")

## Data flow
1. FHEM add-on starts as a Docker container with USB/UART access
2. FHEM server listens on port 8083 inside the container
3. Integration config flow connects to `fhem:8083` (the add-on's hostname)
4. Coordinator polls FHEM via HTTP API, caches device+reading data
5. Sensors and switches are created from FHEM readings
6. Switch commands are sent back to FHEM via HTTP API

## Configuration persistence
- HA persists config entries automatically in `<config>/.storage/core.config_entries`
- Options flow allows users to change settings (host, port, credentials, scan_interval) after initial setup via the UI
- Options are stored separately from initial data; at runtime they are merged (`{**entry.data, **entry.options}`) with options taking precedence
- An update listener triggers integration reload when options change, so new settings take effect immediately without restart

## Add-on web auth
- The add-on's `fhem_user`/`fhem_password` options are applied by `fhem/pre-start.sh`, installed as `/docker/pre-start.sh` and run by the fhem-docker entrypoint before FHEM starts
- The script writes an `allowedWEB` allowed device with a salted SHA256 `basicAuth` hash and `validFor WEB` into `fhem.cfg` (same format as `set ... basicAuth`); the password is never stored in plain text
- Applied on every start from `/data/options.json` and deliberately not saved via FHEM, so changing or clearing the credentials takes effect on restart
- The same script also makes the mapped USB device accessible to the `fhem` user, rewrites stale by-id references in `fhem.cfg` to `/dev/ttyUSB0`, and self-tests opening the device as `fhem` (see USB device mapping)

## FHEM data persistence
- The fhem-docker image hardcodes `/opt/fhem` as its data directory (no env var to relocate it)
- The add-on maps its private `data` storage to `/opt/fhem` (`map: type: data, path: /opt/fhem`)
- `data` is the add-on's private persistent directory, always mounted read/write
- FHEM configuration, logs, and state survive add-on updates and reinstalls

## Sensor configuration persistence
- Users can filter which FHEM devices to monitor via `devices` option (comma-separated list or `*` for all)
- Users can exclude specific readings via `excluded_readings` option (comma-separated list)
- These filters are stored in `entry.options` and persist across HA restarts
- Entity customizations (renamed entities, changed icons, etc.) are persisted by HA's entity registry using stable unique_ids (`{device_name}_{reading_name}`, with a `_switch` suffix for switches)
- Filters apply to both sensors and switches; excluded readings are skipped in both platforms
- The `state` reading is exposed as a sensor (it was previously skipped); only the internal FHEM readings `eventCount`, `saveState`, and `readingsGroup` remain hardcoded-skipped

# Testing
- No automated tests. Verified manually against a live FHEM container (2026-12-27):
  - Add-on web auth: set, change, and clear credentials via `pre-start.sh` (401 unauthenticated/bad, 200 good; hashed only, no duplicates, lines removed when cleared)
  - Switch on/off value mapping for all four binary readings (stubbed-HA unit test)
  - Sensor device-class mapping for `temperature`/`desiredTemperature`/`RSSI`: stubbed-HA unit test plus live test against FHEM at `192.168.47.8:8083` (59 devices, 63 classified sensors; one non-numeric `desiredTemperature='off'` returns `None`, as designed)
  - Import fix after HA reported `ImportError: cannot import name 'SensorDeviceClass' from 'homeassistant.const'`: moved to `homeassistant.components.sensor` and `SIGNAL_STRENGTH_DECIBELS_MILLIWATT`; stub tests corrected to the real HA import layout and re-run against the live instance
  - The accompanying `Detected blocking call to import_module` warning was a knock-on effect, not a separate bug: HA's loader retries a platform import in the event loop only when the executor import fails with `ImportError`, so it disappears once the import is fixed; `async_forward_entry_setups` in `__init__.py` needs no change
  - MAX battery classification (`battery`/`batteryState` to battery %, `ok` to 100, `low` to 10): stubbed-HA unit test plus live test against FHEM at `192.168.47.8:8083` (42 battery sensors, all `ok` to 100.0; the `low` path is unit-tested only)
  - WallMountedThermostat climate entities: stubbed-HA unit test (mode/target mapping, set commands, HEAT resending the last numeric target, invalid values rejected) plus read-only live test against FHEM at `192.168.47.8:8083` (8 wall thermostats detected, 7 climate entities; no commands sent live)
  - USB device permissions: reproduced "Permission denied" for the `fhem` user with a `660 root:root` device node; `pre-start.sh` chmod 666 fixes it (verified in the built image). Supervisor bind-mounts the node read-only, so `chmod` fails with "Read-only file system"; the group-membership fallback was verified against a read-only bind mount (auth path re-verified after the change)
  - CUL868 on HAOS: mapping the host by-id device to `/dev/ttyUSB0` inside the container fixed "Permission denied" (add-on 1.2.8, confirmed by the user 2026-12-27) after chmod, group fallback, `uart: true`, and `apparmor: false` alone had not
  - Integration API (`api.py`) against a live FHEM container: device listing, reading parsing, `set` commands, and Basic Auth (correct accepted, wrong/anonymous rejected) all work after switching to CSRF-token + plain-text parsing

# Process
- Ask clarifying questions

