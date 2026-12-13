"""Switch platform for Araknis Networks Switch (port admin & PoE toggles)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import AraknisSwitchCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up port admin and PoE toggle switches."""
    coordinator: AraknisSwitchCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SwitchEntity] = []

    if coordinator.data and coordinator.data.ports:
        for port_id in sorted(coordinator.data.ports.keys()):
            port = coordinator.data.ports[port_id]
            entities.append(AraknisPortAdminSwitch(coordinator, port_id))
            if port.poe_capable:
                entities.append(AraknisPortPoeSwitch(coordinator, port_id))

    async_add_entities(entities)


class AraknisPortAdminSwitch(
    CoordinatorEntity[AraknisSwitchCoordinator], SwitchEntity
):
    """Switch entity to enable or disable a physical switch port."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:ethernet"

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id}"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_admin"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        port = self.coordinator.data.ports.get(self._port_id)
        return port.admin_up if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        port = self.coordinator.data.ports.get(self._port_id)
        if not port:
            return None
        return {
            "port_id": port.port_id,
            "port_name": port.name,
            "alias": port.alias,
            "oper_up": port.oper_up,
            "speed_mbps": port.speed_mbps,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the switch port."""
        await self.coordinator.async_set_port_admin(self._port_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the switch port."""
        await self.coordinator.async_set_port_admin(self._port_id, False)


class AraknisPortPoeSwitch(
    CoordinatorEntity[AraknisSwitchCoordinator], SwitchEntity
):
    """Switch entity to toggle PoE power delivery on a switch port."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:power-plug"

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id} PoE"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_poe"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        port = self.coordinator.data.ports.get(self._port_id)
        return port.poe_enabled if port else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        port = self.coordinator.data.ports.get(self._port_id)
        if not port:
            return None
        return {
            "port_id": port.port_id,
            "poe_status": port.poe_status,
            "poe_power_w": port.poe_power_w,
            "poe_class": port.poe_class,
            "poe_priority": port.poe_priority,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable PoE on the switch port."""
        await self.coordinator.async_set_poe_enabled(self._port_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable PoE on the switch port."""
        await self.coordinator.async_set_poe_enabled(self._port_id, False)
