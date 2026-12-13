"""Async SSH CLI client for Araknis Networks switches."""

from __future__ import annotations

import asyncio
import logging
import time

import asyncssh

from ..const import DEFAULT_MODEL, DEFAULT_SSH_PORT, KNOWN_MODELS
from ..models import PortData, SwitchData, SwitchSettings, SwitchSystemStats
from .base import AraknisClientError, AraknisConnectionError, BaseSwitchClient
from .cli_parsers import (
    parse_cpu_usage,
    parse_disk_usage,
    parse_interfaces_output,
    parse_memory_usage,
    parse_poe_output,
    parse_system_info,
    parse_vlans_output,
)

_LOGGER = logging.getLogger(__name__)


class SshSwitchClient(BaseSwitchClient):
    """SSH client for Araknis switches (supports modern & legacy embedded SSH)."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_SSH_PORT,
        username: str = "araknis",
        password: str = "",
        enable_password: str = "",
        model_hint: str = DEFAULT_MODEL,
        timeout: int = 10,
    ) -> None:
        super().__init__(host=host, timeout=timeout)
        self.port = port
        self.username = username
        self.password = password
        self.enable_password = enable_password
        self.model_hint = model_hint
        self._lock = asyncio.Lock()

    async def _connect(self) -> asyncssh.SSHClientConnection:
        """Open an SSH connection compatible with embedded switch SSH stacks."""
        try:
            return await asyncio.wait_for(
                asyncssh.connect(
                    self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password,
                    known_hosts=None,
                    preferred_auth="password,keyboard-interactive",
                    kex_algs="+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
                    encryption_algs="+aes128-cbc,3des-cbc",
                    server_host_key_algs="+ssh-rsa",
                ),
                timeout=self.timeout,
            )
        except (OSError, asyncssh.Error, asyncio.TimeoutError) as err:
            raise AraknisConnectionError(
                f"SSH connection to {self.host}:{self.port} failed: {err}"
            ) from err

    async def async_run_commands(self, commands: list[str]) -> dict[str, str]:
        """Execute a batch of CLI commands over an interactive SSH shell session."""
        outputs: dict[str, str] = {}
        async with self._lock:
            conn = await self._connect()
            try:
                async with conn.create_process(
                    term_type="dumb", term_size=(200, 50)
                ) as proc:
                    await self._drain(proc.stdout, wait=0.6)

                    # Enter privileged/enable mode if needed
                    if self.enable_password:
                        proc.stdin.write("enable\n")
                        prompt_out = await self._drain(proc.stdout, wait=0.5)
                        if "password" in prompt_out.lower():
                            proc.stdin.write(f"{self.enable_password}\n")
                            await self._drain(proc.stdout, wait=0.5)

                    # Disable paging where supported
                    proc.stdin.write("terminal length 0\n")
                    await self._drain(proc.stdout, wait=0.3)

                    for cmd in commands:
                        proc.stdin.write(f"{cmd}\n")
                        out = await self._drain(proc.stdout, wait=0.8)
                        outputs[cmd] = out
            except (OSError, asyncssh.Error, asyncio.TimeoutError) as err:
                raise AraknisClientError(
                    f"SSH command execution failed on {self.host}: {err}"
                ) from err
            finally:
                conn.close()
                await conn.wait_closed()
        return outputs

    async def _drain(
        self,
        stream: asyncssh.SSHReader[str],
        wait: float = 0.6,
    ) -> str:
        """Read available output until idle timeout."""
        chunks: list[str] = []
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout
        idle_timeout = wait
        while loop.time() < deadline:
            try:
                chunk = await asyncio.wait_for(stream.read(4096), timeout=idle_timeout)
                if not chunk:
                    break
                chunks.append(chunk)
                idle_timeout = 0.25
                # Handle --More-- pagination automatically
                if "--more--" in chunk.lower():
                    break
            except asyncio.TimeoutError:
                break
        return "".join(chunks)

    async def async_test_connection(self) -> dict[str, str]:
        """Verify SSH credentials and collect basic system identity."""
        outputs = await self.async_run_commands(["show system", "show version"])
        combined = "\n".join(outputs.values())
        settings = SwitchSettings(model=self.model_hint, ip_address=self.host)
        stats = SwitchSystemStats()
        parse_system_info(combined, settings, stats)
        return {
            "hostname": settings.hostname or self.host,
            "model": settings.model or self.model_hint,
            "firmware": settings.firmware_version,
            "mac": settings.mac_address,
            "sys_descr": combined[:200].strip(),
        }

    async def async_fetch_resources_only(self, stats: SwitchSystemStats) -> None:
        """Fetch only CPU, RAM, and Disk stats (used by Hybrid mode)."""
        outputs = await self.async_run_commands(
            ["show cpu", "show memory", "show flash", "top -bn1", "free", "df -k"]
        )
        parse_cpu_usage(outputs.get("show cpu", "") + "\n" + outputs.get("top -bn1", ""), stats)
        parse_memory_usage(outputs.get("show memory", "") + "\n" + outputs.get("free", ""), stats)
        parse_disk_usage(outputs.get("show flash", "") + "\n" + outputs.get("df -k", ""), stats)

    async def async_fetch_data(self) -> SwitchData:
        """Fetch full switch snapshot via SSH CLI."""
        commands = [
            "show system",
            "show version",
            "show interfaces status",
            "show poe",
            "show cpu",
            "show memory",
            "show flash",
            "show vlan",
            "top -bn1",
            "free",
            "df -k",
        ]
        outputs = await self.async_run_commands(commands)

        settings = SwitchSettings(
            hostname=self.host,
            model=self.model_hint,
            ip_address=self.host,
            management_protocol="ssh",
        )
        stats = SwitchSystemStats()
        ports: dict[int, PortData] = {}

        parse_system_info(
            outputs.get("show system", "") + "\n" + outputs.get("show version", ""),
            settings,
            stats,
        )
        parse_interfaces_output(outputs.get("show interfaces status", ""), ports)
        parse_poe_output(outputs.get("show poe", ""), ports, stats)
        parse_cpu_usage(
            outputs.get("show cpu", "") + "\n" + outputs.get("top -bn1", ""), stats
        )
        parse_memory_usage(
            outputs.get("show memory", "") + "\n" + outputs.get("free", ""), stats
        )
        parse_disk_usage(
            outputs.get("show flash", "") + "\n" + outputs.get("df -k", ""), stats
        )
        vlans = parse_vlans_output(outputs.get("show vlan", ""))
        if vlans:
            settings.vlans = vlans

        # Ensure default port count skeleton if CLI returned minimal output
        if not ports and settings.model in KNOWN_MODELS:
            spec = KNOWN_MODELS[settings.model]
            for idx in range(1, spec["ports"] + 1):
                ports[idx] = PortData(
                    port_id=idx,
                    if_index=idx,
                    name=f"SFP {idx}" if idx > spec["poe_ports"] and spec["poe_ports"] > 0 else f"Port {idx}",
                    is_sfp=idx > spec["poe_ports"] and spec["poe_ports"] > 0,
                    poe_capable=idx <= spec["poe_ports"],
                )

        return SwitchData(
            host=self.host,
            available=True,
            settings=settings,
            stats=stats,
            ports=ports,
            last_poll_ts=time.monotonic(),
        )

    async def async_set_port_admin(self, port_id: int, enabled: bool) -> None:
        """Enable or disable a switch port via CLI."""
        action = "no shutdown" if enabled else "shutdown"
        await self.async_run_commands(
            [
                "configure",
                f"interface gigabitethernet {port_id}",
                action,
                "exit",
                "exit",
            ]
        )

    async def async_set_poe_enabled(self, port_id: int, enabled: bool) -> None:
        """Enable or disable PoE on a switch port via CLI."""
        action = "power inline auto" if enabled else "power inline never"
        await self.async_run_commands(
            [
                "configure",
                f"interface gigabitethernet {port_id}",
                action,
                "exit",
                "exit",
            ]
        )

    async def async_reboot(self) -> None:
        """Reboot the switch over SSH CLI."""
        _LOGGER.info("Sending reboot command to Araknis switch %s via SSH", self.host)
        try:
            await self.async_run_commands(["reload", "y", "reboot"])
        except AraknisClientError:
            # Connection drop during reboot is expected
            _LOGGER.debug("SSH connection closed during reboot of %s (expected)", self.host)
