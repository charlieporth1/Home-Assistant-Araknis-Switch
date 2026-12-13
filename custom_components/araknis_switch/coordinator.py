"""DataUpdateCoordinator for Araknis Networks switches."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .clients import (
    AraknisClientError,
    BaseSwitchClient,
    HybridSwitchClient,
    SnmpSwitchClient,
    SshSwitchClient,
    TelnetSwitchClient,
)
from .clients.base import compute_bandwidth_and_aggregates
from .const import (
    CONF_CLI_ENABLE_PASSWORD,
    CONF_CLI_PASSWORD,
    CONF_CLI_PORT,
    CONF_CLI_USERNAME,
    CONF_MODEL,
    CONF_POE_CYCLE_DELAY,
    CONF_POLL_INTERVAL,
    CONF_PORT_COUNT,
    CONF_PROTOCOL,
    CONF_SNMP_PORT,
    CONF_SNMP_READ_COMMUNITY,
    CONF_SNMP_V3_AUTH_KEY,
    CONF_SNMP_V3_AUTH_PROTOCOL,
    CONF_SNMP_V3_PRIV_KEY,
    CONF_SNMP_V3_PRIV_PROTOCOL,
    CONF_SNMP_V3_USER,
    CONF_SNMP_VERSION,
    CONF_SNMP_WRITE_COMMUNITY,
    DEFAULT_MODEL,
    DEFAULT_POE_CYCLE_DELAY,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_PORT_COUNT,
    DEFAULT_SNMP_PORT,
    DEFAULT_SNMP_READ_COMMUNITY,
    DEFAULT_SNMP_WRITE_COMMUNITY,
    DEFAULT_SSH_PORT,
    DEFAULT_TELNET_PORT,
    DOMAIN,
    MANUFACTURER,
    PROTOCOL_SNMP,
    PROTOCOL_SNMP_SSH,
    PROTOCOL_SNMP_TELNET,
    PROTOCOL_SSH,
    PROTOCOL_TELNET,
    SNMP_AUTH_NONE,
    SNMP_PRIV_NONE,
    SNMP_V2C,
)
from .models import SwitchData

_LOGGER = logging.getLogger(__name__)


def build_client(config: dict[str, Any]) -> BaseSwitchClient:
    """Instantiate the appropriate protocol client from config entry data."""
    host = config[CONF_HOST]
    protocol = config.get(CONF_PROTOCOL, PROTOCOL_SNMP)
    model_hint = config.get(CONF_MODEL, DEFAULT_MODEL)
    port_count = int(config.get(CONF_PORT_COUNT, DEFAULT_PORT_COUNT))

    def _make_snmp() -> SnmpSwitchClient:
        return SnmpSwitchClient(
            host=host,
            port=int(config.get(CONF_SNMP_PORT, DEFAULT_SNMP_PORT)),
            version=config.get(CONF_SNMP_VERSION, SNMP_V2C),
            read_community=config.get(
                CONF_SNMP_READ_COMMUNITY, DEFAULT_SNMP_READ_COMMUNITY
            ),
            write_community=config.get(
                CONF_SNMP_WRITE_COMMUNITY, DEFAULT_SNMP_WRITE_COMMUNITY
            ),
            v3_user=config.get(CONF_SNMP_V3_USER, ""),
            v3_auth_protocol=config.get(CONF_SNMP_V3_AUTH_PROTOCOL, SNMP_AUTH_NONE),
            v3_auth_key=config.get(CONF_SNMP_V3_AUTH_KEY, ""),
            v3_priv_protocol=config.get(CONF_SNMP_V3_PRIV_PROTOCOL, SNMP_PRIV_NONE),
            v3_priv_key=config.get(CONF_SNMP_V3_PRIV_KEY, ""),
            port_count_override=port_count,
            model_hint=model_hint,
        )

    def _make_ssh() -> SshSwitchClient:
        return SshSwitchClient(
            host=host,
            port=int(config.get(CONF_CLI_PORT, DEFAULT_SSH_PORT)),
            username=config.get(CONF_CLI_USERNAME, "araknis"),
            password=config.get(CONF_CLI_PASSWORD, ""),
            enable_password=config.get(CONF_CLI_ENABLE_PASSWORD, ""),
            model_hint=model_hint,
        )

    def _make_telnet() -> TelnetSwitchClient:
        return TelnetSwitchClient(
            host=host,
            port=int(config.get(CONF_CLI_PORT, DEFAULT_TELNET_PORT)),
            username=config.get(CONF_CLI_USERNAME, "araknis"),
            password=config.get(CONF_CLI_PASSWORD, ""),
            enable_password=config.get(CONF_CLI_ENABLE_PASSWORD, ""),
            model_hint=model_hint,
        )

    if protocol == PROTOCOL_SSH:
        return _make_ssh()
    if protocol == PROTOCOL_TELNET:
        return _make_telnet()
    if protocol == PROTOCOL_SNMP_SSH:
        return HybridSwitchClient(_make_snmp(), _make_ssh(), PROTOCOL_SNMP_SSH)
    if protocol == PROTOCOL_SNMP_TELNET:
        return HybridSwitchClient(_make_snmp(), _make_telnet(), PROTOCOL_SNMP_TELNET)
    return _make_snmp()


class AraknisSwitchCoordinator(DataUpdateCoordinator[SwitchData]):
    """Coordinator managing polling and control for a single Araknis switch."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        merged = {**entry.data, **entry.options}
        self.host: str = merged[CONF_HOST]
        self.switch_name: str = merged.get(CONF_NAME) or f"Araknis {self.host}"
        self.poe_cycle_delay: int = int(
            merged.get(CONF_POE_CYCLE_DELAY, DEFAULT_POE_CYCLE_DELAY)
        )
        self.client: BaseSwitchClient = build_client(merged)
        self._previous_data: SwitchData | None = None

        poll_interval = int(merged.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL))

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.host}",
            update_interval=timedelta(seconds=poll_interval),
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant Device Registry metadata for this switch."""
        settings = self.data.settings if self.data else None
        model = (
            settings.model
            if settings and settings.model
            else self.entry.data.get(CONF_MODEL, DEFAULT_MODEL)
        )
        sw_version = (
            settings.firmware_version
            if settings and settings.firmware_version
            else None
        )
        serial = settings.serial_number if settings and settings.serial_number else None
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.switch_name,
            manufacturer=MANUFACTURER,
            model=model,
            sw_version=sw_version,
            serial_number=serial,
            configuration_url=f"http://{self.host}",
        )

    async def _async_update_data(self) -> SwitchData:
        """Fetch switch state and calculate bandwidth deltas."""
        try:
            snapshot = await self.client.async_fetch_data()
        except AraknisClientError as err:
            raise UpdateFailed(f"Error communicating with {self.host}: {err}") from err
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(
                f"Unexpected error polling Araknis switch {self.host}: {err}"
            ) from err

        enriched = compute_bandwidth_and_aggregates(snapshot, self._previous_data)
        self._previous_data = enriched
        return enriched

    async def async_set_port_admin(self, port_id: int, enabled: bool) -> None:
        """Enable or disable a switch port and refresh state."""
        await self.client.async_set_port_admin(port_id, enabled)
        if self.data and port_id in self.data.ports:
            self.data.ports[port_id].admin_up = enabled
            if not enabled:
                self.data.ports[port_id].oper_up = False
            self.async_set_updated_data(self.data)
        await self.async_request_refresh()

    async def async_set_poe_enabled(self, port_id: int, enabled: bool) -> None:
        """Enable or disable PoE on a switch port and refresh state."""
        await self.client.async_set_poe_enabled(port_id, enabled)
        if self.data and port_id in self.data.ports:
            self.data.ports[port_id].poe_enabled = enabled
            if not enabled:
                self.data.ports[port_id].poe_status = "disabled"
                self.data.ports[port_id].poe_power_w = 0.0
            self.async_set_updated_data(self.data)
        await self.async_request_refresh()

    async def async_cycle_poe_port(
        self, port_id: int, delay: int | None = None
    ) -> None:
        """Power-cycle PoE on a port (disable -> wait -> enable)."""
        wait_s = self.poe_cycle_delay if delay is None else max(1, int(delay))
        _LOGGER.info(
            "Cycling PoE on %s port %s (delay=%ss)", self.host, port_id, wait_s
        )
        await self.client.async_set_poe_enabled(port_id, False)
        await asyncio.sleep(wait_s)
        await self.client.async_set_poe_enabled(port_id, True)
        await self.async_request_refresh()

    async def async_reboot(self) -> None:
        """Reboot the switch."""
        await self.client.async_reboot()

    async def async_shutdown(self) -> None:
        """Release underlying protocol client resources."""
        await self.client.async_close()
