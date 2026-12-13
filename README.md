# Araknis Networks Switch Integration for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.6%2B-blue.svg)](https://www.home-assistant.io/)

A full-featured Home Assistant custom integration, Lovelace card suite, and fleet dashboard for **Araknis Networks** managed switches — built and tested with the **AN-310-SW-8** (and compatible with AN-310, AN-210, AN-220, and AN-520 series switches).

---

## Features

- **Multi-Switch Support**: Add as many Araknis switches as you have via the Home Assistant UI (`Settings → Devices & Services → Add Integration`). Each switch registers as its own device with isolated entities.
- **Flexible Protocols**:
  - **SNMP + SSH (Recommended)**: Fast SNMP polling for ports, 64-bit bandwidth counters, PoE, and VLANs + SSH for remote switch reboot, CPU/RAM/Disk fallback, and CLI write fallback.
  - **SNMP Only** (`v1`, `v2c`, or `v3` with MD5/SHA/SHA256 + DES/AES/AES256).
  - **SNMP + Telnet** hybrid.
  - **SSH Only** or **Telnet Only** (pure `asyncio` Telnet client — 100% Python 3.13/3.14 compatible).
- **Port & PoE Control**:
  - Administratively enable/disable individual switch ports (`switch.<name>_port_<n>`).
  - Toggle PoE power delivery per port (`switch.<name>_port_<n>_poe`).
  - One-click **PoE Power Cycle** button per port (`button.<name>_port_<n>_poe_cycle`) with configurable off-delay.
- **Bandwidth Telemetry**:
  - Per-port **Rx**, **Tx**, and **Total** bandwidth sensors (Mbps) with 64-bit counter wraparound protection.
  - Switch-wide **Total Bandwidth**, **Total Rx Bandwidth**, and **Total Tx Bandwidth** sensors.
- **Power Usage (PoE)**:
  - **PoE Power Usage** (W), **PoE Power Budget** (W), **PoE Utilization** (%), available power, and per-port PoE draw/class/status.
- **System Health & Stats**:
  - **CPU Usage** (%), **RAM Usage** (% + used/total/free MB), **Disk/Flash Usage** (% + used/total/free MB).
  - **Uptime**, **Active Ports**, **Total Port Errors & Discards**, **Temperature** (if exposed by switch), and **Connectivity** binary sensor.
- **Switch Settings**:
  - `sensor.<name>_switch_settings` exposing hostname, model, firmware version, serial number, IP, MAC, location, contact, management protocol, STP mode, VLANs, and full port summary.
- **Remote Reboot**:
  - `button.<name>_reboot_switch` and `araknis_switch.reboot_switch` service (requires SSH or Telnet enabled).
- **Built-in Custom Lovelace Cards & Dashboard**:
  - Auto-registered at `/araknis_switch/araknis-switch-card.js` — no manual Lovelace resource config needed.
  - `custom:araknis-switch-card`: Interactive rack faceplate with link/PoE LEDs, expandable port drawer (bandwidth + port/PoE toggles + PoE cycle), bandwidth table tab, settings & stats tab, and reboot button with confirmation.
  - `custom:araknis-switches-fleet-card`: Auto-discovers every configured Araknis switch and renders aggregate fleet KPIs + individual switch cards.
  - Ready-to-use multi-view dashboard in [`dashboards/araknis_switches_dashboard.yaml`](dashboards/araknis_switches_dashboard.yaml).

---

## Protocol Support Matrix

| Feature | SNMP + SSH *(Recommended)* | SNMP + Telnet | SNMP Only | SSH Only | Telnet Only |
|---|:---:|:---:|:---:|:---:|:---:|
| Port Link Status & Bandwidth | Yes (64-bit) | Yes (64-bit) | Yes (64-bit) | Limited | Limited |
| Toggle Port Admin State | Yes (SNMP + CLI fallback) | Yes | Yes (Write community) | Yes | Yes |
| Toggle / Cycle PoE Ports | Yes (SNMP + CLI fallback) | Yes | Yes (Write community) | Yes | Yes |
| PoE Power & Budget | Yes | Yes | Yes | Yes | Yes |
| CPU / RAM / Disk Usage | Yes (MIB + CLI fallback) | Yes | If MIB exposed | Yes | Yes |
| Switch Settings & VLANs | Yes | Yes | Yes | Yes | Yes |
| Remote Switch Reboot | Yes (SSH) | Yes (Telnet) | No | Yes | Yes |

---

## Preparing Your Araknis AN-310-SW-8

1. Log into your Araknis switch's local Web UI (or OvrC local WebConnect).
2. **Enable SNMP** (*System / Network → SNMP*):
   - Enable SNMP `v2c` (or `v3`).
   - Configure a **Read Community** (e.g., `public`).
   - Configure a **Write Community** (e.g., `private`) to allow Home Assistant to toggle ports and PoE via SNMP.
3. **Enable SSH or Telnet** (*Access Management → HTTP/Telnet/SSH*):
   - Change the default administrator password first (required by Araknis firmware before SSH/Telnet can be enabled).
   - Enable **SSH** (port 22, recommended) or **Telnet** (port 23) for remote switch reboot and CLI fallback.

---

## Installation

### Option 1: HACS (Custom Repository)
1. In Home Assistant, open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add this repository URL with category **Integration**.
3. Install **Araknis Networks Switch** and restart Home Assistant.

### Option 2: Manual Installation
1. Copy `custom_components/araknis_switch` into your Home Assistant `/config/custom_components/` directory.
2. *(Optional)* Copy `dashboards/araknis_switches_dashboard.yaml` into `/config/dashboards/`.
3. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & Services → + Add Integration**.
2. Search for **Araknis Networks Switch**.
3. Enter your switch's **Name**, **Host / IP Address**, **Model** (default `AN-310-SW-8`), and **Management Protocol**.
4. Enter SNMP settings (v1/v2c community strings or v3 USM credentials) and/or SSH/Telnet credentials.
5. Repeat to add additional Araknis switches.
6. Click **Configure** on any switch entry to adjust **Poll Interval** (default `30s`), **PoE Cycle Delay** (default `5s`), or **Port Count Override**.

---

## Custom Cards & Dashboard

The integration automatically registers `/araknis_switch/araknis-switch-card.js` with Home Assistant's frontend.

### Single Switch Card
```yaml
type: custom:araknis-switch-card
entity: sensor.araknis_switch_switch_settings # Optional: leave blank to auto-detect
title: Main Rack AN-310-SW-8
show_header: true
```

### Multi-Switch Fleet Card (Auto-Discovers All Switches)
```yaml
type: custom:araknis-switches-fleet-card
title: Araknis Switches Fleet
```

### Adding the Included Dashboard
Add the following to your `configuration.yaml` (or paste `dashboards/araknis_switches_dashboard.yaml` into a new UI Dashboard's Raw Configuration Editor):

```yaml
lovelace:
  dashboards:
    araknis-switches:
      mode: yaml
      title: Araknis Switches
      icon: mdi:switch
      show_in_sidebar: true
      filename: dashboards/araknis_switches_dashboard.yaml
```

---

## Services

| Service | Parameters | Description |
|---|---|---|
| `araknis_switch.reboot_switch` | `device_id` or `host` | Reboot the target switch (requires SSH/Telnet). |
| `araknis_switch.cycle_poe_port` | `device_id` or `host`, `port`, `delay` (optional) | Turn PoE off, wait `delay` seconds, then restore PoE. |
| `araknis_switch.set_port_state` | `device_id` or `host`, `port`, `enabled` | Enable or disable a switch port. |
| `araknis_switch.set_poe_state` | `device_id` or `host`, `port`, `enabled` | Enable or disable PoE on a switch port. |
| `araknis_switch.refresh` | `device_id` or `host` | Trigger an immediate telemetry poll. |

---

## Running Tests

```bash
python3 -c '
import tests.test_araknis_switch as t
for name in sorted(dir(t)):
    if name.startswith("test_"):
        getattr(t, name)()
        print("PASS:", name)
'
```
