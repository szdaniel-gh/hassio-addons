# FHEM Home Assistant Integration

FHEM home automation server as a Home Assistant OS add-on, with a custom integration for entity discovery.

## Installation

### 1. Install the FHEM Add-on

1. Add this repository to your HA add-on store:
   - Go to **Settings > Add-ons > Add-on Store > ... > Repositories**
   - Add `https://github.com/szdaniel-gh/hassio-addons.git`
2. Install the **FHEM** add-on from the store.
3. Start the add-on. FHEM will be available at `http://<ha-ip>:8083`.

### 2. Install the FHEM Integration

1. Copy `custom_components/fhem/` to your HA config directory:
   ```
   <config>/custom_components/fhem/
   ```
2. Restart Home Assistant.
3. Go to **Settings > Devices & Services > Add Integration > FHEM**.
4. The host defaults to `fhem` (the add-on hostname). Enter credentials if you configured them in the add-on.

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

All settings persist across HA restarts. Changes take effect immediately without restart.

## Features

- Auto-discovers all FHEM devices and creates sensors for each reading
- Creates switch entities for on/off readings (onOff, openClosed, lockedUnlocked, activeInactive)
- Polls FHEM via HTTP API (`/fhem?cmd=...&XHR=1`)
- Change settings after setup via **Configure** button (options flow) — changes apply immediately without restart
- Filter which devices to monitor and which readings to exclude
- Entity customizations (renamed entities, changed icons) persist via HA's entity registry

## USB Device Mapping

The FHEM add-on maps a specific FTDI USB serial device into the container. The device path is configured in `fhem-addon/config.yaml`:

```
/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0
```

This path is stable because it's based on the device's serial number, not the USB port. If you need to use a different device, update the path in `config.yaml` and rebuild the add-on.

To find your device's path, run `ls /dev/serial/by-id/` on the HAOS host.