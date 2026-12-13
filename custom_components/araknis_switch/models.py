"""Data models for the Araknis Networks Switch integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PortData:
    """State and telemetry for a single switch port."""

    port_id: int
    if_index: int
    name: str
    alias: str = ""
    is_sfp: bool = False
    admin_up: bool = True
    oper_up: bool = False
    speed_mbps: int = 0
    duplex: str = "unknown"
    vlan: int | None = None

    # Traffic counters (raw)
    in_octets: int = 0
    out_octets: int = 0
    in_packets: int = 0
    out_packets: int = 0
    in_errors: int = 0
    out_errors: int = 0
    in_discards: int = 0
    out_discards: int = 0

    # Calculated rates (bits per second & Mbps)
    rx_bps: float = 0.0
    tx_bps: float = 0.0
    rx_mbps: float = 0.0
    tx_mbps: float = 0.0
    total_mbps: float = 0.0

    # PoE telemetry
    poe_capable: bool = False
    poe_enabled: bool = False
    poe_status: str = "disabled"
    poe_power_w: float = 0.0
    poe_voltage_v: float | None = None
    poe_current_ma: float | None = None
    poe_class: str = "unknown"
    poe_priority: str = "low"
    poe_group_index: int = 1
    poe_port_index: int | None = None

    @property
    def total_errors(self) -> int:
        """Return combined Rx + Tx errors."""
        return self.in_errors + self.out_errors

    @property
    def total_discards(self) -> int:
        """Return combined Rx + Tx discards."""
        return self.in_discards + self.out_discards

    @property
    def link_status_text(self) -> str:
        """Return a human-readable link status string."""
        if not self.admin_up:
            return "Disabled"
        if not self.oper_up:
            return "Down"
        if self.speed_mbps >= 1000:
            gbps = self.speed_mbps / 1000
            label = f"{int(gbps)}G" if gbps.is_integer() else f"{gbps:.1f}G"
            return f"Up ({label})"
        if self.speed_mbps > 0:
            return f"Up ({self.speed_mbps}M)"
        return "Up"


@dataclass
class SwitchSettings:
    """Configuration and settings metadata for the switch."""

    hostname: str = ""
    model: str = "AN-310-SW-8"
    firmware_version: str = "Unknown"
    serial_number: str = ""
    ip_address: str = ""
    mac_address: str = ""
    sys_descr: str = ""
    location: str = ""
    contact: str = ""
    management_protocol: str = "snmp"
    snmp_version: str = ""
    stp_enabled: bool | None = None
    stp_mode: str = ""
    lldp_enabled: bool | None = None
    igmp_snooping: bool | None = None
    vlans: list[dict[str, Any]] = field(default_factory=list)
    poe_budget_w: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SwitchSystemStats:
    """System-level health, resource usage, power, and aggregate stats."""

    uptime_seconds: int = 0
    cpu_percent: float | None = None
    ram_percent: float | None = None
    ram_used_mb: float | None = None
    ram_total_mb: float | None = None
    disk_percent: float | None = None
    disk_used_mb: float | None = None
    disk_total_mb: float | None = None
    temperature_c: float | None = None
    fan_status: str | None = None

    # PoE aggregate
    poe_budget_w: float = 0.0
    poe_consumption_w: float = 0.0
    poe_utilization_percent: float = 0.0
    poe_available_w: float = 0.0
    poe_oper_status: str = "unknown"

    # Bandwidth aggregate
    total_rx_bps: float = 0.0
    total_tx_bps: float = 0.0
    total_rx_mbps: float = 0.0
    total_tx_mbps: float = 0.0
    total_bandwidth_mbps: float = 0.0

    # Port summary counts
    total_ports: int = 0
    active_ports: int = 0
    disabled_ports: int = 0
    poe_active_ports: int = 0
    total_errors: int = 0
    total_discards: int = 0


@dataclass
class SwitchData:
    """Complete snapshot of an Araknis switch."""

    host: str
    available: bool = True
    settings: SwitchSettings = field(default_factory=SwitchSettings)
    stats: SwitchSystemStats = field(default_factory=SwitchSystemStats)
    ports: dict[int, PortData] = field(default_factory=dict)
    last_poll_ts: float = 0.0
