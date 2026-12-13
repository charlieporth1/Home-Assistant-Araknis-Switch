"""Hybrid SNMP + SSH/Telnet client for Araknis Networks switches."""

from __future__ import annotations

import logging

from ..models import SwitchData
from .base import AraknisClientError, BaseSwitchClient
from .snmp_client import SnmpSwitchClient
from .ssh_client import SshSwitchClient
from .telnet_client import TelnetSwitchClient

_LOGGER = logging.getLogger(__name__)


class HybridSwitchClient(BaseSwitchClient):
    """Combines SNMP (fast telemetry & PoE/port control) with SSH/Telnet (reboot & CLI fallback)."""

    def __init__(
        self,
        snmp_client: SnmpSwitchClient,
        cli_client: SshSwitchClient | TelnetSwitchClient,
        protocol_label: str = "snmp_ssh",
    ) -> None:
        super().__init__(host=snmp_client.host, timeout=snmp_client.timeout)
        self.snmp = snmp_client
        self.cli = cli_client
        self.protocol_label = protocol_label

    async def async_test_connection(self) -> dict[str, str]:
        """Test SNMP connectivity first, and verify CLI credentials."""
        info = await self.snmp.async_test_connection()
        try:
            cli_info = await self.cli.async_test_connection()
            if not info.get("mac") and cli_info.get("mac"):
                info["mac"] = cli_info["mac"]
            if info.get("firmware") in ("", "Unknown") and cli_info.get("firmware"):
                info["firmware"] = cli_info["firmware"]
        except AraknisClientError as err:
            _LOGGER.warning(
                "SNMP succeeded on %s, but secondary CLI test failed: %s",
                self.host,
                err,
            )
            raise
        return info

    async def async_fetch_data(self) -> SwitchData:
        """Fetch primary telemetry via SNMP, supplementing missing CPU/RAM/Disk via CLI."""
        data = await self.snmp.async_fetch_data()
        data.settings.management_protocol = self.protocol_label

        # If SNMP MIBs did not return CPU, RAM, or Disk, try CLI fallback gracefully
        if (
            data.stats.cpu_percent is None
            or data.stats.ram_percent is None
            or data.stats.disk_percent is None
        ):
            try:
                await self.cli.async_fetch_resources_only(data.stats)
            except AraknisClientError as err:
                _LOGGER.debug(
                    "CLI resource supplement skipped for %s: %s", self.host, err
                )
        return data

    async def async_set_port_admin(self, port_id: int, enabled: bool) -> None:
        """Try SNMP SET first; fall back to CLI if SNMP write is rejected."""
        try:
            await self.snmp.async_set_port_admin(port_id, enabled)
        except AraknisClientError as snmp_err:
            _LOGGER.warning(
                "SNMP port toggle failed on %s port %s (%s); falling back to CLI",
                self.host,
                port_id,
                snmp_err,
            )
            await self.cli.async_set_port_admin(port_id, enabled)

    async def async_set_poe_enabled(self, port_id: int, enabled: bool) -> None:
        """Try SNMP SET first; fall back to CLI if SNMP write is rejected."""
        try:
            await self.snmp.async_set_poe_enabled(port_id, enabled)
        except AraknisClientError as snmp_err:
            _LOGGER.warning(
                "SNMP PoE toggle failed on %s port %s (%s); falling back to CLI",
                self.host,
                port_id,
                snmp_err,
            )
            await self.cli.async_set_poe_enabled(port_id, enabled)

    async def async_reboot(self) -> None:
        """Reboot switch via SSH/Telnet CLI."""
        await self.cli.async_reboot()

    async def async_close(self) -> None:
        """Close both SNMP and CLI clients."""
        await self.snmp.async_close()
        await self.cli.async_close()
