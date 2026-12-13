"""Sensor platform for Araknis Networks Switch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    UnitOfDataRate,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AraknisSwitchCoordinator
from .models import PortData, SwitchData


@dataclass(frozen=True, kw_only=True)
class AraknisSwitchSensorDescription(SensorEntityDescription):
    """Describe a switch-level sensor."""

    value_fn: Callable[[SwitchData], Any]
    attrs_fn: Callable[[SwitchData], dict[str, Any]] | None = None


SWITCH_SENSORS: tuple[AraknisSwitchSensorDescription, ...] = (
    # Total Switch Bandwidth
    AraknisSwitchSensorDescription(
        key="total_bandwidth",
        name="Total Bandwidth",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:swap-vertical-bold",
        value_fn=lambda d: d.stats.total_bandwidth_mbps,
        attrs_fn=lambda d: {
            "rx_mbps": d.stats.total_rx_mbps,
            "tx_mbps": d.stats.total_tx_mbps,
            "rx_bps": round(d.stats.total_rx_bps, 1),
            "tx_bps": round(d.stats.total_tx_bps, 1),
        },
    ),
    AraknisSwitchSensorDescription(
        key="total_rx_bandwidth",
        name="Total Rx Bandwidth",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:download-network",
        value_fn=lambda d: d.stats.total_rx_mbps,
    ),
    AraknisSwitchSensorDescription(
        key="total_tx_bandwidth",
        name="Total Tx Bandwidth",
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        device_class=SensorDeviceClass.DATA_RATE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:upload-network",
        value_fn=lambda d: d.stats.total_tx_mbps,
    ),
    # Switch Power Usage (PoE)
    AraknisSwitchSensorDescription(
        key="poe_power_usage",
        name="PoE Power Usage",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flash",
        value_fn=lambda d: d.stats.poe_consumption_w,
        attrs_fn=lambda d: {
            "budget_w": d.stats.poe_budget_w,
            "available_w": d.stats.poe_available_w,
            "utilization_percent": d.stats.poe_utilization_percent,
            "poe_active_ports": d.stats.poe_active_ports,
            "oper_status": d.stats.poe_oper_status,
        },
    ),
    AraknisSwitchSensorDescription(
        key="poe_power_budget",
        name="PoE Power Budget",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:lightning-bolt-circle",
        value_fn=lambda d: d.stats.poe_budget_w,
    ),
    AraknisSwitchSensorDescription(
        key="poe_utilization",
        name="PoE Utilization",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
        value_fn=lambda d: d.stats.poe_utilization_percent,
    ),
    # Switch CPU, RAM, and Disk Usage
    AraknisSwitchSensorDescription(
        key="cpu_usage",
        name="CPU Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:cpu-64-bit",
        value_fn=lambda d: d.stats.cpu_percent,
    ),
    AraknisSwitchSensorDescription(
        key="ram_usage",
        name="RAM Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:memory",
        value_fn=lambda d: d.stats.ram_percent,
        attrs_fn=lambda d: {
            "used_mb": d.stats.ram_used_mb,
            "total_mb": d.stats.ram_total_mb,
            "free_mb": (
                round(d.stats.ram_total_mb - d.stats.ram_used_mb, 1)
                if d.stats.ram_total_mb is not None and d.stats.ram_used_mb is not None
                else None
            ),
        },
    ),
    AraknisSwitchSensorDescription(
        key="disk_usage",
        name="Disk Usage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:harddisk",
        value_fn=lambda d: d.stats.disk_percent,
        attrs_fn=lambda d: {
            "used_mb": d.stats.disk_used_mb,
            "total_mb": d.stats.disk_total_mb,
            "free_mb": (
                round(d.stats.disk_total_mb - d.stats.disk_used_mb, 1)
                if d.stats.disk_total_mb is not None and d.stats.disk_used_mb is not None
                else None
            ),
        },
    ),
    # Switch Stats
    AraknisSwitchSensorDescription(
        key="uptime",
        name="Uptime",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:clock-outline",
        value_fn=lambda d: d.stats.uptime_seconds,
        attrs_fn=lambda d: {"formatted": _format_uptime(d.stats.uptime_seconds)},
    ),
    AraknisSwitchSensorDescription(
        key="active_ports",
        name="Active Ports",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:ethernet",
        value_fn=lambda d: d.stats.active_ports,
        attrs_fn=lambda d: {
            "total_ports": d.stats.total_ports,
            "down_ports": max(
                0, d.stats.total_ports - d.stats.active_ports - d.stats.disabled_ports
            ),
            "disabled_ports": d.stats.disabled_ports,
            "poe_active_ports": d.stats.poe_active_ports,
            "total_errors": d.stats.total_errors,
            "total_discards": d.stats.total_discards,
        },
    ),
    AraknisSwitchSensorDescription(
        key="total_errors",
        name="Total Port Errors",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:alert-circle-outline",
        value_fn=lambda d: d.stats.total_errors,
        attrs_fn=lambda d: {"total_discards": d.stats.total_discards},
    ),
    AraknisSwitchSensorDescription(
        key="temperature",
        name="Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        value_fn=lambda d: d.stats.temperature_c,
    ),
    # Switch Settings (rich attributes for settings inspection & custom card)
    AraknisSwitchSensorDescription(
        key="settings",
        name="Switch Settings",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:cog-outline",
        value_fn=lambda d: d.settings.hostname or d.host,
        attrs_fn=lambda d: {
            "hostname": d.settings.hostname,
            "model": d.settings.model,
            "firmware_version": d.settings.firmware_version,
            "serial_number": d.settings.serial_number,
            "ip_address": d.settings.ip_address,
            "mac_address": d.settings.mac_address,
            "sys_descr": d.settings.sys_descr,
            "location": d.settings.location,
            "contact": d.settings.contact,
            "management_protocol": d.settings.management_protocol,
            "snmp_version": d.settings.snmp_version,
            "stp_enabled": d.settings.stp_enabled,
            "stp_mode": d.settings.stp_mode,
            "lldp_enabled": d.settings.lldp_enabled,
            "igmp_snooping": d.settings.igmp_snooping,
            "poe_budget_w": d.settings.poe_budget_w,
            "vlan_count": len(d.settings.vlans),
            "vlans": d.settings.vlans,
            "port_count": len(d.ports),
            "ports_summary": [
                {
                    "port_id": p.port_id,
                    "name": p.name,
                    "alias": p.alias,
                    "is_sfp": p.is_sfp,
                    "admin_up": p.admin_up,
                    "oper_up": p.oper_up,
                    "speed_mbps": p.speed_mbps,
                    "vlan": p.vlan,
                    "rx_mbps": p.rx_mbps,
                    "tx_mbps": p.tx_mbps,
                    "total_mbps": p.total_mbps,
                    "errors": p.total_errors,
                    "poe_capable": p.poe_capable,
                    "poe_enabled": p.poe_enabled,
                    "poe_status": p.poe_status,
                    "poe_power_w": p.poe_power_w,
                    "poe_class": p.poe_class,
                }
                for p in sorted(d.ports.values(), key=lambda x: x.port_id)
            ],
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Araknis switch sensors from a config entry."""
    coordinator: AraknisSwitchCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [
        AraknisSwitchSensor(coordinator, desc) for desc in SWITCH_SENSORS
    ]

    if coordinator.data and coordinator.data.ports:
        for port_id in sorted(coordinator.data.ports.keys()):
            port = coordinator.data.ports[port_id]
            entities.extend(
                [
                    AraknisPortBandwidthSensor(coordinator, port_id, "rx"),
                    AraknisPortBandwidthSensor(coordinator, port_id, "tx"),
                    AraknisPortBandwidthSensor(coordinator, port_id, "total"),
                    AraknisPortStatusSensor(coordinator, port_id),
                ]
            )
            if port.poe_capable:
                entities.append(AraknisPortPoePowerSensor(coordinator, port_id))

    async_add_entities(entities)


class AraknisSwitchSensor(CoordinatorEntity[AraknisSwitchCoordinator], SensorEntity):
    """Switch-level telemetry or settings sensor."""

    entity_description: AraknisSwitchSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: AraknisSwitchCoordinator,
        description: AraknisSwitchSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.coordinator.data or not self.entity_description.attrs_fn:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class AraknisPortBandwidthSensor(
    CoordinatorEntity[AraknisSwitchCoordinator], SensorEntity
):
    """Per-port Rx / Tx / Total bandwidth sensor (Mbps)."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfDataRate.MEGABITS_PER_SECOND
    _attr_device_class = SensorDeviceClass.DATA_RATE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: AraknisSwitchCoordinator,
        port_id: int,
        direction: str,
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._direction = direction
        label_map = {
            "rx": ("Rx Bandwidth", "mdi:download-network-outline"),
            "tx": ("Tx Bandwidth", "mdi:upload-network-outline"),
            "total": ("Bandwidth", "mdi:swap-vertical"),
        }
        label, icon = label_map[direction]
        self._attr_name = f"Port {port_id} {label}"
        self._attr_icon = icon
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_port_{port_id}_{direction}_bandwidth"
        )
        self._attr_device_info = coordinator.device_info

    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_id)

    @property
    def native_value(self) -> float | None:
        port = self._port()
        if port is None:
            return None
        if self._direction == "rx":
            return port.rx_mbps
        if self._direction == "tx":
            return port.tx_mbps
        return port.total_mbps

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port()
        if port is None:
            return None
        return {
            "port_id": port.port_id,
            "port_name": port.name,
            "alias": port.alias,
            "rx_bps": round(port.rx_bps, 1),
            "tx_bps": round(port.tx_bps, 1),
            "in_octets": port.in_octets,
            "out_octets": port.out_octets,
            "in_packets": port.in_packets,
            "out_packets": port.out_packets,
            "errors": port.total_errors,
            "discards": port.total_discards,
            "speed_mbps": port.speed_mbps,
        }


class AraknisPortStatusSensor(
    CoordinatorEntity[AraknisSwitchCoordinator], SensorEntity
):
    """Per-port link status sensor."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:ethernet-cable"

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id} Status"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_status"
        self._attr_device_info = coordinator.device_info

    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_id)

    @property
    def native_value(self) -> str | None:
        port = self._port()
        return port.link_status_text if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port()
        if port is None:
            return None
        return {
            "port_id": port.port_id,
            "if_index": port.if_index,
            "port_name": port.name,
            "alias": port.alias,
            "is_sfp": port.is_sfp,
            "admin_up": port.admin_up,
            "oper_up": port.oper_up,
            "speed_mbps": port.speed_mbps,
            "duplex": port.duplex,
            "vlan": port.vlan,
            "errors_in": port.in_errors,
            "errors_out": port.out_errors,
            "discards_in": port.in_discards,
            "discards_out": port.out_discards,
        }


class AraknisPortPoePowerSensor(
    CoordinatorEntity[AraknisSwitchCoordinator], SensorEntity
):
    """Per-port PoE power delivery sensor (Watts)."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:flash-outline"

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id} PoE Power"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_poe_power"
        self._attr_device_info = coordinator.device_info

    def _port(self) -> PortData | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.ports.get(self._port_id)

    @property
    def native_value(self) -> float | None:
        port = self._port()
        return port.poe_power_w if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        port = self._port()
        if port is None:
            return None
        return {
            "port_id": port.port_id,
            "poe_enabled": port.poe_enabled,
            "poe_status": port.poe_status,
            "poe_class": port.poe_class,
            "poe_priority": port.poe_priority,
            "voltage_v": port.poe_voltage_v,
            "current_ma": port.poe_current_ma,
        }


def _format_uptime(seconds: int) -> str:
    days, rem = divmod(max(0, int(seconds)), 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    if mins or hours or days:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)
