"""Pure-asyncio Telnet CLI client for Araknis Networks switches (Python 3.13/3.14 safe)."""

from __future__ import annotations

import asyncio
import logging
import time

from ..const import DEFAULT_MODEL, DEFAULT_TELNET_PORT, KNOWN_MODELS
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

# Telnet IAC constants (RFC 854)
_IAC = 255
_DONT = 254
_DO = 253
_WONT = 252
_WILL = 251
_SB = 250
_SE = 240


def _strip_telnet_iac(data: bytes) -> tuple[bytes, bytes]:
    """Strip Telnet IAC negotiations and return (clean_bytes, response_bytes)."""
    clean = bytearray()
    reply = bytearray()
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == _IAC and i + 1 < n:
            cmd = data[i + 1]
            if cmd in (_DO, _DONT, _WILL, _WONT) and i + 2 < n:
                opt = data[i + 2]
                # Politely refuse all options so output stays plain text
                if cmd == _DO:
                    reply.extend((_IAC, _WONT, opt))
                elif cmd == _WILL:
                    reply.extend((_IAC, _DONT, opt))
                i += 3
                continue
            if cmd == _SB:
                # Skip subnegotiation until IAC SE
                j = i + 2
                while j + 1 < n and not (data[j] == _IAC and data[j + 1] == _SE):
                    j += 1
                i = j + 2
                continue
            if cmd == _IAC:
                clean.append(_IAC)
                i += 2
                continue
            i += 2
            continue
        clean.append(b)
        i += 1
    return bytes(clean), bytes(reply)


class TelnetSwitchClient(BaseSwitchClient):
    """Pure-asyncio Telnet client for Araknis switches."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_TELNET_PORT,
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

    async def _read_until_idle(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        initial_wait: float = 0.8,
    ) -> str:
        """Read clean text from Telnet stream until idle."""
        buf = bytearray()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout
        wait = initial_wait
        while loop.time() < deadline:
            try:
                raw = await asyncio.wait_for(reader.read(4096), timeout=wait)
                if not raw:
                    break
                clean, reply = _strip_telnet_iac(raw)
                if reply:
                    writer.write(reply)
                    await writer.drain()
                buf.extend(clean)
                wait = 0.25
            except asyncio.TimeoutError:
                break
        return buf.decode("utf-8", errors="ignore")

    async def async_run_commands(self, commands: list[str]) -> dict[str, str]:
        """Connect over Telnet, authenticate, and run CLI commands."""
        outputs: dict[str, str] = {}
        async with self._lock:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port),
                    timeout=self.timeout,
                )
            except (OSError, asyncio.TimeoutError) as err:
                raise AraknisConnectionError(
                    f"Telnet connection to {self.host}:{self.port} failed: {err}"
                ) from err

            try:
                banner = await self._read_until_idle(reader, writer, initial_wait=1.0)
                lower_banner = banner.lower()

                if any(p in lower_banner for p in ("username", "login", "user:")):
                    writer.write(f"{self.username}\r\n".encode())
                    await writer.drain()
                    pw_prompt = await self._read_until_idle(reader, writer, initial_wait=0.8)
                    if "password" in pw_prompt.lower():
                        writer.write(f"{self.password}\r\n".encode())
                        await writer.drain()
                        auth_resp = await self._read_until_idle(reader, writer, initial_wait=0.8)
                        if any(f in auth_resp.lower() for f in ("invalid", "failed", "incorrect", "denied")):
                            raise AraknisConnectionError("Telnet authentication failed")
                elif "password" in lower_banner:
                    writer.write(f"{self.password}\r\n".encode())
                    await writer.drain()
                    await self._read_until_idle(reader, writer, initial_wait=0.8)

                if self.enable_password:
                    writer.write(b"enable\r\n")
                    await writer.drain()
                    en_out = await self._read_until_idle(reader, writer, initial_wait=0.5)
                    if "password" in en_out.lower():
                        writer.write(f"{self.enable_password}\r\n".encode())
                        await writer.drain()
                        await self._read_until_idle(reader, writer, initial_wait=0.5)

                writer.write(b"terminal length 0\r\n")
                await writer.drain()
                await self._read_until_idle(reader, writer, initial_wait=0.3)

                for cmd in commands:
                    writer.write(f"{cmd}\r\n".encode())
                    await writer.drain()
                    outputs[cmd] = await self._read_until_idle(
                        reader, writer, initial_wait=0.7
                    )
            except AraknisConnectionError:
                raise
            except (OSError, asyncio.TimeoutError) as err:
                raise AraknisClientError(
                    f"Telnet command execution failed on {self.host}: {err}"
                ) from err
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:  # noqa: BLE001
                    pass

        return outputs

    async def async_test_connection(self) -> dict[str, str]:
        """Verify Telnet connectivity and collect basic system identity."""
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
        """Fetch full switch snapshot via Telnet CLI."""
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
            management_protocol="telnet",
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
        """Enable or disable a switch port via Telnet CLI."""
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
        """Enable or disable PoE on a switch port via Telnet CLI."""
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
        """Reboot the switch over Telnet CLI."""
        _LOGGER.info("Sending reboot command to Araknis switch %s via Telnet", self.host)
        try:
            await self.async_run_commands(["reload", "y", "reboot"])
        except AraknisClientError:
            _LOGGER.debug("Telnet connection closed during reboot of %s (expected)", self.host)
