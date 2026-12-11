# Architecture
- Operating system: Home Assistant OS (HAOS) on Raspberry Pi
- Home Assistant: HAOS with add-on support
- FHEM: runs as an HA add-on, exposes HTTP API on port 8083
- USB radio/transceiver: mapped to the FHEM add-on container via `usb: true` and `uart: true` in config.yaml

# Task
- Create a Home Assistant compatible app for the FHEM solution
- FHEM Url: https://fhem.de/#Download
- Home Assistant App should be able to map USB connected device.

# Design Decisions

## Integration type: Custom component + HA add-on
- HAOS has a proper add-on system for running FHEM as a container
- The add-on (`fhem-addon/`) runs the official FHEM Docker image with USB device support
- The custom integration (`custom_components/fhem/`) connects to the add-on's HTTP API
- Add-on hostname in HAOS is `fhem` (the add-on slug), accessible on port 8083

## Communication: FHEM HTTP API
- FHEM exposes `/fhem?cmd=<command>&XHR=1` for all operations
- Supports list, get, set commands with optional basic auth
- Simple, well-documented, no additional dependencies beyond aiohttp

## Entity model: Auto-discovery
- Polls all FHEM devices on configurable interval (default 30s)
- Creates one sensor per reading per device
- Creates switch entities for binary readings (onOff, openClosed, lockedUnlocked, activeInactive)
- Device info derived from FHEM device TYPE attribute

## USB device mapping
- The FHEM add-on maps a specific USB serial device via the `devices` field in `config.yaml`
- Device path: `/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0` (FTDI FT232R with serial A50285BI)
- The symlink is stable across USB port changes because it's based on the device serial number
- Only this specific device is accessible to the container (more secure than mapping all USB devices)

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

## Sensor configuration persistence
- Users can filter which FHEM devices to monitor via `devices` option (comma-separated list or `*` for all)
- Users can exclude specific readings via `excluded_readings` option (comma-separated list)
- These filters are stored in `entry.options` and persist across HA restarts
- Entity customizations (renamed entities, changed icons, etc.) are persisted by HA's entity registry using stable unique_ids (`{device_name}_{reading_name}`)
- Filters apply to both sensors and switches; excluded readings are skipped in both platforms

# Testing
- No testing is required.

# Process
- Ask clarifying questions

