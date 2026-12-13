"""The Araknis Networks Switch integration."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr

from .const import (
    DOMAIN,
    FRONTEND_DIR,
    FRONTEND_SCRIPT_FILE,
    FRONTEND_SCRIPT_URL,
    PLATFORMS,
    SERVICE_CYCLE_POE,
    SERVICE_REBOOT,
    SERVICE_REFRESH,
    SERVICE_SET_POE,
    SERVICE_SET_PORT,
)
from .coordinator import AraknisSwitchCoordinator

_LOGGER = logging.getLogger(__name__)

_FRONTEND_REGISTERED_KEY = f"{DOMAIN}_frontend_registered"
_SERVICES_REGISTERED_KEY = f"{DOMAIN}_services_registered"


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the Araknis Switch component (register frontend card)."""
    await _async_register_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up an Araknis switch from a config entry."""
    await _async_register_frontend(hass)

    coordinator = AraknisSwitchCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    _register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an Araknis switch config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: AraknisSwitchCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and auto-load the custom Lovelace switch card."""
    if hass.data.get(_FRONTEND_REGISTERED_KEY):
        return

    card_path = Path(__file__).parent / FRONTEND_DIR / FRONTEND_SCRIPT_FILE
    if not card_path.exists():
        _LOGGER.warning("Araknis frontend card not found at %s", card_path)
        return

    if hasattr(hass, "http") and hass.http is not None:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(FRONTEND_SCRIPT_URL, str(card_path), cache_headers=False)]
        )
        add_extra_js_url(hass, FRONTEND_SCRIPT_URL)
        hass.data[_FRONTEND_REGISTERED_KEY] = True
        _LOGGER.debug("Registered Araknis Switch Lovelace card at %s", FRONTEND_SCRIPT_URL)


def _resolve_coordinator(
    hass: HomeAssistant, call: ServiceCall
) -> AraknisSwitchCoordinator:
    """Resolve target AraknisSwitchCoordinator from device_id, host, or single entry."""
    coordinators: dict[str, AraknisSwitchCoordinator] = hass.data.get(DOMAIN, {})
    if not coordinators:
        raise HomeAssistantError("No Araknis switches are currently configured.")

    device_id = call.data.get("device_id")
    if device_id:
        dev_reg = dr.async_get(hass)
        device = dev_reg.async_get(device_id)
        if device:
            for entry_id in device.config_entries:
                if entry_id in coordinators:
                    return coordinators[entry_id]
        raise HomeAssistantError(f"Araknis switch device '{device_id}' not found.")

    host = call.data.get("host")
    if host:
        for coord in coordinators.values():
            if coord.host == host:
                return coord
        raise HomeAssistantError(f"Araknis switch with host '{host}' not found.")

    if len(coordinators) == 1:
        return next(iter(coordinators.values()))

    raise HomeAssistantError(
        "Multiple Araknis switches configured; specify 'device_id' or 'host'."
    )


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once."""
    if hass.data.get(_SERVICES_REGISTERED_KEY):
        return

    base_target = {
        vol.Optional("device_id"): cv.string,
        vol.Optional("host"): cv.string,
    }

    async def handle_reboot(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_reboot()

    async def handle_cycle_poe(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_cycle_poe_port(
            port_id=call.data["port"],
            delay=call.data.get("delay"),
        )

    async def handle_set_port(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_set_port_admin(
            port_id=call.data["port"],
            enabled=call.data["enabled"],
        )

    async def handle_set_poe(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_set_poe_enabled(
            port_id=call.data["port"],
            enabled=call.data["enabled"],
        )

    async def handle_refresh(call: ServiceCall) -> None:
        coord = _resolve_coordinator(hass, call)
        await coord.async_request_refresh()

    hass.services.async_register(
        DOMAIN, SERVICE_REBOOT, handle_reboot, schema=vol.Schema(base_target)
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CYCLE_POE,
        handle_cycle_poe,
        schema=vol.Schema(
            {
                **base_target,
                vol.Required("port"): vol.All(vol.Coerce(int), vol.Range(min=1, max=52)),
                vol.Optional("delay"): vol.All(vol.Coerce(int), vol.Range(min=1, max=60)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_PORT,
        handle_set_port,
        schema=vol.Schema(
            {
                **base_target,
                vol.Required("port"): vol.All(vol.Coerce(int), vol.Range(min=1, max=52)),
                vol.Required("enabled"): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_POE,
        handle_set_poe,
        schema=vol.Schema(
            {
                **base_target,
                vol.Required("port"): vol.All(vol.Coerce(int), vol.Range(min=1, max=52)),
                vol.Required("enabled"): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REFRESH, handle_refresh, schema=vol.Schema(base_target)
    )

    hass.data[_SERVICES_REGISTERED_KEY] = True
