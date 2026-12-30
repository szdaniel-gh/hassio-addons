# FHEM Home Assistant Integration

FHEM home automation server as a Home Assistant OS add-on, with a custom integration for entity discovery.

## Environment Support

| Environment | Add-on | Integration |
|-------------|--------|-------------|
| **Home Assistant OS** | Yes — install from add-on store | Yes — defaults work out of the box |
| **Home Assistant Core** | No — no Supervisor | Yes — requires external FHEM, set host manually |

On **HA Core**, FHEM must run separately (native install or Docker). Map the USB device to the FHEM process (e.g., `--device=/dev/serial/by-id/...` in Docker), then point the integration at its address.

## Installation

### Home Assistant OS

#### 1. Install the FHEM Add-on

1. Add this repository to your HA add-on store:
   - Go to **Settings > Add-ons > Add-on Store > ... > Repositories**
   - Add `https://github.com/szdaniel-gh/hassio-addons.git`
2. Install the **FHEM** add-on from the store.
3. Start the add-on. FHEM will be available at `http://<ha-ip>:8083`.

#### 2. Install the FHEM Integration

1. Copy `custom_components/fhem/` to your HA config directory:
   ```
   <config>/custom_components/fhem/
   ```
2. Restart Home Assistant.
3. Go to **Settings > Devices & Services > Add Integration > FHEM**.
4. The host defaults to `fhem` (the add-on hostname). Enter credentials if you configured them in the add-on.

### Home Assistant Core

1. Install and start FHEM separately (native or Docker), with USB device access.
2. Copy `custom_components/fhem/` to your HA config directory:
   ```
   <config>/custom_components/fhem/
   ```
3. Restart Home Assistant.
4. Go to **Settings > Devices & Services > Add Integration > FHEM**.
5. Set **host** to your FHEM server's address (the default `fhem` only resolves on HA OS).

## Configuration

### Initial Setup

| Field | Default | Description |
|-------|---------|-------------|
| host | fhem | FHEM add-on hostname |
| port | 8083 | FHEM WEB port |
| username | - | FHEM auth user (optional) |
| password | - | FHEM auth password (optional) |
| scan_interval | 30 | Poll interval in seconds |

### Advanced Options (via Configure button)

| Field | Default | Description |
|-------|---------|-------------|
| devices | * | Comma-separated list of device names to monitor, or `*` for all |
| excluded_readings | - | Comma-separated list of reading names to skip |

All settings persist across HA restarts. Integration changes take effect immediately without restart.

### Add-on Options (FHEM add-on only)

| Field | Default | Description |
|-------|---------|-------------|
| fhem_user | - | FHEM web username (optional) |
| fhem_password | - | FHEM web password (optional) |

Set both to require Basic Auth on the FHEM web interface. The add-on applies them on start via `fhem/pre-start.sh`, storing only a salted SHA256 hash in `fhem.cfg` — the password is never stored in plain text. Leave both empty for no authentication. Changes take effect when the add-on restarts (changing options restarts it).

## Features

- Auto-discovers all FHEM devices and creates sensors for each reading
- Advertises `temperature`/`desiredTemperature` readings as temperature sensors (°C) and `RSSI` as a signal-strength sensor (dBm); other readings stay generic
- Advertises MAX `battery`/`batteryState` readings as battery sensors (%), mapping `ok` to 100 and `low` to 10; other types stay generic
- Creates one climate entity per WallMountedThermostat (measured + target temperature, off/heat/auto); heating thermostats keep plain sensors
- Creates switch entities for on/off readings (onOff, openClosed, lockedUnlocked, activeInactive), each with its own on/off values
- Optional FHEM web authentication via add-on options (hashed, applied on start)
- FTDI USB device mapped to `/dev/ttyUSB0` inside the container (CUL868 works on HAOS)
- Polls FHEM via HTTP API (`/fhem?cmd=...&XHR=1`)
- Change settings after setup via **Configure** button (options flow) — changes apply immediately without restart
- Filter which devices to monitor and which readings to exclude
- Entity customizations (renamed entities, changed icons) persist via HA's entity registry

## USB Device Mapping

The FHEM add-on maps a specific FTDI USB serial device into the container at a fixed path. The host path is configured in `fhem/config.yaml`:

```
/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0  ->  /dev/ttyUSB0
```

The host path is stable because it's based on the device's serial number, not the USB port, and FHEM always sees `/dev/ttyUSB0` inside the container — opening via the by-id path failed with "Permission denied" on HAOS, while the fixed `/dev/ttyUSB0` mapping works. `pre-start.sh` rewrites any stale by-id references in `fhem.cfg` (e.g. the `CUL868` define) to `/dev/ttyUSB0` on start and logs whether the `fhem` user can open the device. If you need to use a different device, update the host path in `config.yaml` (and `OLD_DEVICE_PATH` in `fhem/pre-start.sh`) and rebuild the add-on. The add-on also sets `uart: true` (device-cgroup access for `ttyUSB`), and `pre-start.sh` makes the mapped device accessible to the `fhem` user on start (chmod, or group membership if the device is bind-mounted read-only). AppArmor stays enabled — the fixed `/dev/ttyUSB0` path works under the default profile.

To find your device's path, run `ls /dev/serial/by-id/` on the HAOS host.

## Data Persistence

FHEM stores all its configuration, logs, and state in `/opt/fhem` inside the container. The add-on maps its private persistent `data` directory to `/opt/fhem`, so your FHEM setup survives add-on updates and reinstalls.

The data lives in the add-on's private storage (managed by the HA Supervisor) and is not directly accessible from the HA file browser.