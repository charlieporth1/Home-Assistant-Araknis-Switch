"""Unit and protocol tests for the Araknis Networks Switch integration."""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

# Load package modules directly without requiring full Home Assistant runtime locally
ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "custom_components" / "araknis_switch"


def _bootstrap_package() -> None:
    if "araknis_switch" in sys.modules:
        return
    pkg = types.ModuleType("araknis_switch")
    pkg.__path__ = [str(PKG_DIR)]
    sys.modules["araknis_switch"] = pkg

    clients_pkg = types.ModuleType("araknis_switch.clients")
    clients_pkg.__path__ = [str(PKG_DIR / "clients")]
    sys.modules["araknis_switch.clients"] = clients_pkg


_bootstrap_package()

from araknis_switch.clients.base import compute_bandwidth_and_aggregates  # noqa: E402
from araknis_switch.clients.cli_parsers import (  # noqa: E402
    parse_cpu_usage,
    parse_disk_usage,
    parse_firmware_from_text,
    parse_interfaces_output,
    parse_memory_usage,
    parse_model_from_text,
    parse_poe_output,
    parse_system_info,
    parse_uptime_to_seconds,
    parse_vlans_output,
)
from araknis_switch.clients.telnet_client import (  # noqa: E402
    TelnetSwitchClient,
    _strip_telnet_iac,
)
from araknis_switch.models import (  # noqa: E402
    PortData,
    SwitchData,
    SwitchSettings,
    SwitchSystemStats,
)


def test_parse_model_and_firmware() -> None:
    descr = "Araknis Networks AN-310-SW-R-8-POE Managed Switch Firmware v1.3.20"
    assert parse_model_from_text(descr) == "AN-310-SW-R-8-POE"
    assert parse_firmware_from_text(descr) == "1.3.20"


def test_parse_uptime_to_seconds() -> None:
    assert parse_uptime_to_seconds("2d 3h 4m 5s") == 2 * 86400 + 3 * 3600 + 4 * 60 + 5
    assert parse_uptime_to_seconds("01:10:05") == 3600 + 600 + 5


def test_parse_system_cpu_ram_disk() -> None:
    settings = SwitchSettings()
    stats = SwitchSystemStats()

    parse_system_info(
        """
        System Name: Rack-AN310
        Model: AN-310-SW-8
        Firmware Version: 1.3.22
        Serial Number: AK3108001234
        MAC Address: 00-11-22-33-44-55
        System Location: Main Closet
        Uptime: 10d 2h 15m 0s
        Temperature: 43.5 C
        """,
        settings,
        stats,
    )
    assert settings.hostname == "Rack-AN310"
    assert settings.model == "AN-310-SW-8"
    assert settings.firmware_version == "1.3.22"
    assert settings.serial_number == "AK3108001234"
    assert settings.mac_address == "00:11:22:33:44:55"
    assert settings.location == "Main Closet"
    assert stats.uptime_seconds == 10 * 86400 + 2 * 3600 + 15 * 60
    assert stats.temperature_c == 43.5

    parse_cpu_usage("CPU:  14% usr   4% sys   0% nic  82% idle", stats)
    assert stats.cpu_percent == 18.0

    parse_memory_usage("Mem:  262144  131072  131072  0  0", stats)
    assert stats.ram_percent == 50.0
    assert stats.ram_total_mb == 256.0
    assert stats.ram_used_mb == 128.0

    parse_disk_usage(
        "Filesystem 1K-blocks Used Available Use% Mounted on\n"
        "/dev/mtdblock3 32768 16384 16384 50% /\n",
        stats,
    )
    assert stats.disk_percent == 50.0
    assert stats.disk_total_mb == 32.0
    assert stats.disk_used_mb == 16.0


def test_parse_interfaces_poe_and_vlans() -> None:
    ports: dict[int, PortData] = {}
    stats = SwitchSystemStats()

    parse_interfaces_output(
        """
        Port  Status   Admin     Speed  Duplex
        1     Up       Enabled   1000M  Full
        2     Down     Enabled   Auto   Auto
        3     Disabled Disabled  --     --
        sfp9  Up       Enabled   1G     Full
        """,
        ports,
    )
    assert ports[1].oper_up is True
    assert ports[1].speed_mbps == 1000
    assert ports[2].oper_up is False
    assert ports[2].admin_up is True
    assert ports[3].admin_up is False
    assert ports[9].is_sfp is True
    assert ports[9].speed_mbps == 1000

    parse_poe_output(
        """
        Total PoE Power: 130 W
        Used PoE Power: 18.5 W
        1   Enable   Delivering   12.3W   Class 4
        2   Enable   Searching    0.0W    Class 0
        3   Disable  Disabled     0.0W    Class 0
        """,
        ports,
        stats,
    )
    assert stats.poe_budget_w == 130.0
    assert stats.poe_consumption_w == 18.5
    assert ports[1].poe_capable is True
    assert ports[1].poe_enabled is True
    assert ports[1].poe_status == "delivering_power"
    assert ports[1].poe_power_w == 12.3
    assert ports[3].poe_enabled is False

    vlans = parse_vlans_output("1 default active\n10 Management active\n20 Cameras active\n")
    assert len(vlans) == 3
    assert vlans[1] == {"id": 10, "name": "Management"}


def test_bandwidth_and_aggregates() -> None:
    prev = SwitchData(
        host="192.168.1.10",
        last_poll_ts=100.0,
        ports={
            1: PortData(port_id=1, if_index=1, name="Port 1", admin_up=True, oper_up=True, in_octets=1_000_000, out_octets=2_000_000, poe_capable=True, poe_enabled=True, poe_status="delivering_power", poe_power_w=10.0),
            2: PortData(port_id=2, if_index=2, name="Port 2", admin_up=False, oper_up=False, in_octets=0, out_octets=0),
        },
    )
    curr = SwitchData(
        host="192.168.1.10",
        last_poll_ts=110.0,  # 10 seconds elapsed
        settings=SwitchSettings(poe_budget_w=130.0),
        ports={
            # +1,250,000 bytes in 10s = 1,000,000 bps = 1.0 Mbps
            1: PortData(port_id=1, if_index=1, name="Port 1", admin_up=True, oper_up=True, in_octets=2_250_000, out_octets=4_500_000, in_errors=2, out_errors=1, poe_capable=True, poe_enabled=True, poe_status="delivering_power", poe_power_w=13.0),
            2: PortData(port_id=2, if_index=2, name="Port 2", admin_up=False, oper_up=False, in_octets=0, out_octets=0),
        },
    )

    result = compute_bandwidth_and_aggregates(curr, prev)
    assert result.ports[1].rx_mbps == 1.0
    assert result.ports[1].tx_mbps == 2.0
    assert result.ports[1].total_mbps == 3.0
    assert result.stats.total_bandwidth_mbps == 3.0
    assert result.stats.active_ports == 1
    assert result.stats.disabled_ports == 1
    assert result.stats.poe_active_ports == 1
    assert result.stats.poe_consumption_w == 13.0
    assert result.stats.poe_utilization_percent == 10.0
    assert result.stats.poe_available_w == 117.0
    assert result.stats.total_errors == 3


def test_telnet_iac_stripping() -> None:
    # IAC DO ECHO (255, 253, 1) + IAC WILL SGA (255, 251, 3) + "Username: "
    raw = bytes([255, 253, 1, 255, 251, 3]) + b"Username: "
    clean, reply = _strip_telnet_iac(raw)
    assert clean == b"Username: "
    # Reply should be IAC WONT ECHO (255, 252, 1) + IAC DONT SGA (255, 254, 3)
    assert reply == bytes([255, 252, 1, 255, 254, 3])


def test_telnet_client_roundtrip() -> None:
    async def _run() -> None:
        async def handle_client(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            writer.write(b"Username: ")
            await writer.drain()
            await reader.readline()
            writer.write(b"Password: ")
            await writer.drain()
            await reader.readline()
            writer.write(b"AN-310-SW-8# ")
            await writer.drain()
            while True:
                line = await reader.readline()
                if not line:
                    break
                cmd = line.decode().strip()
                if cmd == "show system":
                    writer.write(
                        b"System Name: Lab-AN310\r\nModel: AN-310-SW-8\r\nFirmware Version: 1.3.20\r\nUptime: 1d 2h 0m 0s\r\nAN-310-SW-8# "
                    )
                elif cmd == "show interfaces status":
                    writer.write(b"1 Up Enabled 1000M Full\r\n2 Down Enabled Auto Auto\r\nAN-310-SW-8# ")
                elif cmd == "show poe":
                    writer.write(b"Total PoE Power: 130 W\r\nUsed PoE Power: 15.2 W\r\n1 Enable Delivering 15.2W Class 4\r\nAN-310-SW-8# ")
                elif cmd == "show cpu":
                    writer.write(b"CPU utilization: 22%\r\nAN-310-SW-8# ")
                elif cmd == "show memory":
                    writer.write(b"Memory Utilization: 41%\r\nAN-310-SW-8# ")
                elif cmd == "show flash":
                    writer.write(b"Flash utilization: 35%\r\nAN-310-SW-8# ")
                else:
                    writer.write(b"AN-310-SW-8# ")
                await writer.drain()
            writer.close()

        server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            client = TelnetSwitchClient(
                host="127.0.0.1", port=port, username="araknis", password="secret", timeout=4
            )
            data = await client.async_fetch_data()
            assert data.settings.hostname == "Lab-AN310"
            assert data.settings.model == "AN-310-SW-8"
            assert data.settings.firmware_version == "1.3.20"
            assert data.stats.cpu_percent == 22.0
            assert data.stats.ram_percent == 41.0
            assert data.stats.disk_percent == 35.0
            assert data.stats.poe_consumption_w == 15.2
            assert data.ports[1].oper_up is True
            assert data.ports[1].poe_power_w == 15.2
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(_run())
