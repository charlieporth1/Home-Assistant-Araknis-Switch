"""Button platform for Araknis Networks Switch (reboot, refresh, PoE cycle)."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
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
    """Set up Araknis switch action buttons."""
    coordinator: AraknisSwitchCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[ButtonEntity] = [
        AraknisRebootButton(coordinator),
        AraknisRefreshButton(coordinator),
    ]

    if coordinator.data and coordinator.data.ports:
        for port_id in sorted(coordinator.data.ports.keys()):
            if coordinator.data.ports[port_id].poe_capable:
                entities.append(AraknisPortPoeCycleButton(coordinator, port_id))

    async_add_entities(entities)


class AraknisRebootButton(
    CoordinatorEntity[AraknisSwitchCoordinator], ButtonEntity
):
    """Button to reboot the Araknis switch."""

    _attr_has_entity_name = True
    _attr_name = "Reboot Switch"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:restart-alert"

    def __init__(self, coordinator: AraknisSwitchCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_reboot"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Trigger a remote switch reboot."""
        await self.coordinator.async_reboot()


class AraknisRefreshButton(
    CoordinatorEntity[AraknisSwitchCoordinator], ButtonEntity
):
    """Button to immediately poll the switch."""

    _attr_has_entity_name = True
    _attr_name = "Refresh Telemetry"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: AraknisSwitchCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_refresh"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Force a coordinator refresh."""
        await self.coordinator.async_request_refresh()


class AraknisPortPoeCycleButton(
    CoordinatorEntity[AraknisSwitchCoordinator], ButtonEntity
):
    """Button to power-cycle PoE on a specific port."""

    _attr_has_entity_name = True
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_icon = "mdi:power-cycle"

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id} PoE Cycle"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_poe_cycle"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Power-cycle PoE on this port."""
        await self.coordinator.async_cycle_poe_port(self._port_id)
