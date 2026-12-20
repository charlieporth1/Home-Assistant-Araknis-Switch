# AI Changelog

All notable changes and engineering decisions for `ha-araknis-switch` are documented here.

---

## [1.0.0] - 2026-12-12

### Added
- **Home Assistant Custom Integration (`custom_components/araknis_switch`)**:
  - `manifest.json`, `const.py`, `models.py`, `__init__.py`, `services.yaml`, `strings.json`, `translations/en.json`, and `hacs.json`.
  - **Multi-Switch ConfigFlow & OptionsFlow (`config_flow.py`)**:
    - Supports adding multiple Araknis switches with unique IDs (MAC or `host:port`).
    - Supports 5 management protocols: `snmp_ssh` (recommended hybrid), `snmp` (v1/v2c/v3), `snmp_telnet`, `ssh`, and `telnet`.
    - Pre-populated Araknis model profiles including `AN-310-SW-8`, `AN-310-SW-R-8-POE`, `AN-310-SW-F-8-POE`, `AN-310-SW-R-16-POE`, `AN-310-SW-R-24-POE`, `AN-210`, `AN-220`, and `AN-520`.
    - OptionsFlow for poll interval, PoE cycle delay, and port count override.
  - **Protocol Clients (`clients/`)**:
    - `snmp_client.py`: Async SNMP v1/v2c/v3 client built for `pysnmp 7.1+` (`pysnmp.hlapi.v3arch.asyncio`). Polls `SNMPv2-MIB`, `IF-MIB` / `ifXTable` (64-bit counters with 32-bit fallback), `POWER-ETHERNET-MIB` (RFC 3621), `HOST-RESOURCES-MIB`, `UCD-SNMP-MIB`, `BRIDGE-MIB` / `Q-BRIDGE-MIB`, and `ENTITY-SENSOR-MIB`. Performs SNMP SET for `ifAdminStatus` and `pethPsePortAdminEnable`.
    - `ssh_client.py`: Async SSH client via `asyncssh` with legacy embedded switch cipher/kex compatibility, CLI parsing, port/PoE control, and remote reboot.
    - `telnet_client.py`: Pure-`asyncio` Telnet client (no `telnetlib` dependency — full Python 3.13/3.14 compatibility) with RFC 854 IAC negotiation stripping, login handling, CLI parsing, port/PoE control, and remote reboot.
    - `hybrid_client.py`: Combines SNMP telemetry/control with SSH or Telnet for remote reboot, CPU/RAM/Disk fallback, and CLI write fallback.
    - `cli_parsers.py`: Regex parsers for system info, uptime, CPU, RAM, disk/flash, PoE, interfaces, and VLANs.
    - `base.py`: Abstract client interface + `compute_bandwidth_and_aggregates()` with counter wraparound/reset safety.
  - **Home Assistant Platforms**:
    - `sensor.py`: Total/Rx/Tx bandwidth, PoE usage/budget/utilization, CPU/RAM/Disk usage, uptime, active ports, total port errors, temperature, rich `Switch Settings` sensor, plus per-port Rx/Tx/Total bandwidth, link status, and PoE power sensors.
    - `binary_sensor.py`: Switch connectivity and per-port link binary sensors.
    - `switch.py`: Per-port administrative enable/disable and per-port PoE enable/disable switches.
    - `button.py`: Reboot Switch, Refresh Telemetry, and per-port PoE Power Cycle buttons.
  - **Domain Services**: `reboot_switch`, `cycle_poe_port`, `set_port_state`, `set_poe_state`, and `refresh`.
- **Custom Lovelace Cards (`frontend/araknis-switch-card.js`)**:
  - Auto-served via `StaticPathConfig` + `add_extra_js_url` at `/araknis_switch/araknis-switch-card.js`.
  - `custom:araknis-switch-card` with visual Card Editor (`araknis-switch-card-editor`), interactive rack faceplate, port detail drawer (bandwidth + port/PoE toggles + PoE cycle), bandwidth table tab, settings & stats tab, and reboot confirmation.
  - `custom:araknis-switches-fleet-card` for multi-switch auto-discovery and fleet KPI aggregation.
- **Dashboard (`dashboards/araknis_switches_dashboard.yaml`)**:
  - Two-view Lovelace YAML dashboard (`Fleet Overview` + `Single Switch Detail`).
- **Tests (`tests/test_araknis_switch.py`)**:
  - Unit tests for CLI parsers, bandwidth/aggregate calculations, Telnet IAC negotiation, and an async mock Telnet switch round-trip test.
- **Documentation**: Created `README.md` and `AI-Changelog.md`.

### Fixed During Testing
- Fixed `parse_cpu_usage()` regex precedence in `clients/cli_parsers.py` so BusyBox/Linux `top` lines (`CPU: 14% usr 4% sys ... 82% idle`) compute `100 - idle` (`18.0%`) instead of matching only the `usr` percentage.
- Fixed `config_flow.py` to preserve form validation error messages when re-rendering a step after a failed connection test.

### Deployed & Verified
- Deployed `custom_components/araknis_switch` and `dashboards/araknis_switches_dashboard.yaml` to `max-ubuntu-server` (`Home Assistant 2026.12.0`, `Python 3.14.10`, `pysnmp 7.1.27`, `asyncssh 2.24.1`).
- Validated JSON manifests/translations, JS card syntax (`node --check`), full HA module imports, all 5 protocol client factories, in-container async mock switch E2E test, and clean Home Assistant container restart.

## [1.0.1] - 2026-12-19

### Improved (Live `AN-310-SW-8` Hardware Testing at `192.168.12.227` / `an-310-sw-8.lan`)
- Added `ENTITY-MIB` (`1.3.6.1.2.1.47.1.1.1.1.{10,11,13}`) support to `SnmpSwitchClient` — now automatically reads exact firmware version (`v1.3.10`) and serial number (`ST201300200T842B`) over SNMP.
- Added `LLDP-MIB` (`1.0.8802.1.1.2.1.1.1.0`) detection for `lldp_enabled`.
- Added automatic port alias extraction from Araknis `ifDescr` format (`Port N - <label>` / `SFP N - <label>`) when `ifAlias` is empty.
- Fixed PoE budget fallback so non-PoE `AN-310-SW-8` switches report `0.0 W` budget instead of applying a PoE model default.
- Re-deployed to `max-ubuntu-server` and verified live against `192.168.12.227` (10 ports, 5 VLANs, live Rx/Tx bandwidth, STP, LLDP, firmware, serial, MAC).
- Added Home Assistant local brand icons & logos in `custom_components/araknis_switch/brand/` (`icon.png`, `icon@2x.png`, `dark_icon.png`, `dark_icon@2x.png`, `logo.png`, `logo@2x.png`, `dark_logo.png`, `dark_logo@2x.png`, plus SVG sources).
