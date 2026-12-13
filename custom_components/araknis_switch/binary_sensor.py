"""Binary sensor platform for Araknis Networks Switch."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Set up Araknis switch binary sensors."""
    coordinator: AraknisSwitchCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[BinarySensorEntity] = [AraknisConnectivityBinarySensor(coordinator)]

    if coordinator.data and coordinator.data.ports:
        for port_id in sorted(coordinator.data.ports.keys()):
            entities.append(AraknisPortLinkBinarySensor(coordinator, port_id))

    async_add_entities(entities)


class AraknisConnectivityBinarySensor(
    CoordinatorEntity[AraknisSwitchCoordinator], BinarySensorEntity
):
    """Switch reachability binary sensor."""

    _attr_has_entity_name = True
    _attr_name = "Connectivity"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: AraknisSwitchCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_connectivity"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        return bool(
            self.coordinator.last_update_success
            and self.coordinator.data
            and self.coordinator.data.available
        )


class AraknisPortLinkBinarySensor(
    CoordinatorEntity[AraknisSwitchCoordinator], BinarySensorEntity
):
    """Per-port link up/down binary sensor."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self, coordinator: AraknisSwitchCoordinator, port_id: int
    ) -> None:
        super().__init__(coordinator)
        self._port_id = port_id
        self._attr_name = f"Port {port_id} Link"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_port_{port_id}_link"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.data:
            return None
        port = self.coordinator.data.ports.get(self._port_id)
        return port.oper_up if port else None
