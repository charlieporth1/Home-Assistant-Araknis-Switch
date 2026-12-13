"""CLI output parsers for Araknis / Realtek / Broadcom / Linux-based switches."""

from __future__ import annotations

import re
from typing import Any

from ..models import PortData, SwitchSettings, SwitchSystemStats


def parse_model_from_text(text: str) -> str:
    """Extract an Araknis model identifier (e.g., AN-310-SW-8) from text."""
    match = re.search(r"(AN-\d{3}-SW(?:-[A-Z0-9]+)*)", text, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return ""


def parse_firmware_from_text(text: str) -> str:
    """Extract firmware version string from sysDescr or CLI output."""
    patterns = [
        r"(?:firmware|fw|software|version|ver)[\s:=]+v?([0-9]+\.[0-9]+(?:\.[0-9a-zA-Z_-]+)*)",
        r"\bv([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)\b",
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            return match.group(1)
    return ""


def parse_uptime_to_seconds(text: str) -> int:
    """Parse human-readable uptime strings (e.g. '12d 4h 30m 10s' or '5 days, 02:14:09')."""
    total = 0
    days = re.search(r"(\d+)\s*(?:days?|d)\b", text, re.IGNORECASE)
    hours = re.search(r"(\d+)\s*(?:hours?|hrs?|h)\b", text, re.IGNORECASE)
    mins = re.search(r"(\d+)\s*(?:minutes?|mins?|m)\b", text, re.IGNORECASE)
    secs = re.search(r"(\d+)\s*(?:seconds?|secs?|s)\b", text, re.IGNORECASE)

    if days:
        total += int(days.group(1)) * 86400
    if hours:
        total += int(hours.group(1)) * 3600
    if mins:
        total += int(mins.group(1)) * 60
    if secs:
        total += int(secs.group(1))

    if total == 0:
        hms = re.search(r"(\d+):(\d{2}):(\d{2})", text)
        if hms:
            total = (
                int(hms.group(1)) * 3600
                + int(hms.group(2)) * 60
                + int(hms.group(3))
            )
    return total


def parse_system_info(output: str, settings: SwitchSettings, stats: SwitchSystemStats) -> None:
    """Parse `show system` / `show version` / `uname` CLI output."""
    if not output:
        return

    model = parse_model_from_text(output)
    if model:
        settings.model = model

    fw = parse_firmware_from_text(output)
    if fw:
        settings.firmware_version = fw

    for line in output.splitlines():
        clean = line.strip()
        lower = clean.lower()
        if ":" not in clean:
            continue
        key, _, val = clean.partition(":")
        key_l = key.strip().lower()
        val = val.strip()
        if not val:
            continue

        if any(k in key_l for k in ("system name", "hostname", "host name")):
            settings.hostname = val
        elif any(k in key_l for k in ("serial", "s/n")):
            settings.serial_number = val
        elif "mac" in key_l and re.search(r"[0-9a-f]{2}[:-][0-9a-f]{2}", val, re.I):
            settings.mac_address = val.upper().replace("-", ":")
        elif "location" in key_l:
            settings.location = val
        elif "contact" in key_l:
            settings.contact = val
        elif "uptime" in key_l or "up time" in lower:
            secs = parse_uptime_to_seconds(val)
            if secs > 0:
                stats.uptime_seconds = secs
        elif "temp" in key_l:
            t_match = re.search(r"(-?\d+(?:\.\d+)?)", val)
            if t_match:
                stats.temperature_c = float(t_match.group(1))


def parse_cpu_usage(output: str, stats: SwitchSystemStats) -> None:
    """Parse CPU usage from `show cpu`, `top -bn1`, or `/proc/loadavg`."""
    if not output:
        return

    # Pattern 1: BusyBox/Linux top line: "CPU:  12% usr   3% sys ... 85% idle"
    idle_m = re.search(r"(\d+(?:\.\d+)?)\s*%?\s*(?:id|idle)\b", output, re.IGNORECASE)
    if idle_m:
        idle = float(idle_m.group(1))
        stats.cpu_percent = round(max(0.0, min(100.0, 100.0 - idle)), 1)
        return

    # Pattern 2: "CPU utilization: 18%" or "5 sec: 12%"
    m = re.search(
        r"(?:cpu\s*(?:usage|utilization|load)?|5\s*sec(?:onds?)?)\s*[:=]\s*(\d+(?:\.\d+)?)\s*%",
        output,
        re.IGNORECASE,
    )
    if m:
        stats.cpu_percent = round(float(m.group(1)), 1)


def parse_memory_usage(output: str, stats: SwitchSystemStats) -> None:
    """Parse RAM usage from `show memory` or Linux `free` output."""
    if not output:
        return

    # Pattern 1: Linux `free` ("Mem:  262144  112000  150144 ...")
    mem_line = re.search(
        r"Mem:\s+(\d+)\s+(\d+)\s+(\d+)", output, re.IGNORECASE
    )
    if mem_line:
        total = float(mem_line.group(1))
        used = float(mem_line.group(2))
        if total > 0:
            # Heuristic: > 10000 means KB, else MB
            divisor = 1024.0 if total > 10000 else 1.0
            stats.ram_total_mb = round(total / divisor, 1)
            stats.ram_used_mb = round(used / divisor, 1)
            stats.ram_percent = round((used / total) * 100.0, 1)
            return

    # Pattern 2: "Memory Utilization: 42%"
    pct = re.search(
        r"(?:mem(?:ory)?|ram)\s*(?:usage|utilization)?\s*[:=]\s*(\d+(?:\.\d+)?)\s*%",
        output,
        re.IGNORECASE,
    )
    if pct:
        stats.ram_percent = round(float(pct.group(1)), 1)

    total_m = re.search(
        r"total\s*(?:mem(?:ory)?|ram)?\s*[:=]\s*(\d+(?:\.\d+)?)\s*(kb|mb|gb|bytes)?",
        output,
        re.IGNORECASE,
    )
    used_m = re.search(
        r"used\s*(?:mem(?:ory)?|ram)?\s*[:=]\s*(\d+(?:\.\d+)?)\s*(kb|mb|gb|bytes)?",
        output,
        re.IGNORECASE,
    )
    if total_m and used_m:
        t_mb = _to_mb(float(total_m.group(1)), total_m.group(2) or "mb")
        u_mb = _to_mb(float(used_m.group(1)), used_m.group(2) or "mb")
        if t_mb > 0:
            stats.ram_total_mb = round(t_mb, 1)
            stats.ram_used_mb = round(u_mb, 1)
            if stats.ram_percent is None:
                stats.ram_percent = round((u_mb / t_mb) * 100.0, 1)


def parse_disk_usage(output: str, stats: SwitchSystemStats) -> None:
    """Parse flash/disk usage from `show flash` or `df -k` output."""
    if not output:
        return

    # Pattern 1: `df` output lines ("/dev/mtdblock3   32768  14336  18432  44% /")
    best_pct: float | None = None
    best_total_mb: float | None = None
    best_used_mb: float | None = None
    for line in output.splitlines():
        m = re.search(
            r"^\S+\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+(\S+)", line.strip()
        )
        if m:
            total_k = float(m.group(1))
            used_k = float(m.group(2))
            pct = float(m.group(4))
            mount = m.group(5)
            if mount == "/" or best_pct is None:
                best_pct = pct
                best_total_mb = round(total_k / 1024.0, 1)
                best_used_mb = round(used_k / 1024.0, 1)
                if mount == "/":
                    break

    if best_pct is not None:
        stats.disk_percent = best_pct
        stats.disk_total_mb = best_total_mb
        stats.disk_used_mb = best_used_mb
        return

    # Pattern 2: "Flash utilization: 38%"
    pct_m = re.search(
        r"(?:flash|disk|storage)\s*(?:usage|utilization)?\s*[:=]\s*(\d+(?:\.\d+)?)\s*%",
        output,
        re.IGNORECASE,
    )
    if pct_m:
        stats.disk_percent = round(float(pct_m.group(1)), 1)


def parse_poe_output(
    output: str,
    ports: dict[int, PortData],
    stats: SwitchSystemStats,
) -> None:
    """Parse `show poe` / `show power inline` output."""
    if not output:
        return

    budget_m = re.search(
        r"(?:total|max(?:imum)?|budget|nominal)\s*(?:poe\s*)?power\s*[:=]?\s*(\d+(?:\.\d+)?)\s*w",
        output,
        re.IGNORECASE,
    )
    if budget_m:
        stats.poe_budget_w = float(budget_m.group(1))

    used_m = re.search(
        r"(?:used|consumed|consumption|allocated|current)\s*(?:poe\s*)?power\s*[:=]?\s*(\d+(?:\.\d+)?)\s*w",
        output,
        re.IGNORECASE,
    )
    if used_m:
        stats.poe_consumption_w = float(used_m.group(1))

    # Per-port rows: e.g., "1   Enable   Delivering   12.4W   Class 4   High"
    # or "gi1/0/1  auto  on  8.2  Class3"
    for line in output.splitlines():
        row = re.match(
            r"^\s*(?:gi\d+/\d+/|ge|port\s*|fa\d+/\d+/)?(\d+)\s+"
            r"(enable\w*|disable\w*|auto|on|off)\s+"
            r"(deliver\w*|search\w*|on|off|fault\w*|disabled|powered\w*)\s+"
            r"(\d+(?:\.\d+)?)\s*(?:w|mw)?",
            line,
            re.IGNORECASE,
        )
        if not row:
            continue
        port_id = int(row.group(1))
        admin_str = row.group(2).lower()
        status_str = row.group(3).lower()
        watts = float(row.group(4))
        if "mw" in line.lower() and watts > 100:
            watts = round(watts / 1000.0, 2)

        port = ports.get(port_id)
        if port is None:
            port = PortData(port_id=port_id, if_index=port_id, name=f"Port {port_id}")
            ports[port_id] = port

        port.poe_capable = True
        port.poe_enabled = admin_str in ("enable", "enabled", "auto", "on")
        if "deliver" in status_str or status_str in ("on", "powered"):
            port.poe_status = "delivering_power"
        elif "search" in status_str:
            port.poe_status = "searching"
        elif "fault" in status_str:
            port.poe_status = "fault"
        else:
            port.poe_status = "disabled"
        port.poe_power_w = round(watts, 2)


def parse_interfaces_output(output: str, ports: dict[int, PortData]) -> None:
    """Parse `show interfaces status` / `show ports` CLI output."""
    if not output:
        return

    for line in output.splitlines():
        # Example: "1   Up   Enabled   1000M   Full   1"
        # or "gi1  connected  1000  full  1"
        m = re.match(
            r"^\s*(?:gi\d+/\d+/|ge|sfp|port\s*|eth)?(\d+)\s+"
            r"(up|down|connected|notconnect|disabled|err-disabled)\s+"
            r"(?:(enabled|disabled|up|down)\s+)?"
            r"(\d+(?:\.\d+)?[mgk]?|auto|--|-)?\s*"
            r"(full|half|auto|--|-)?",
            line,
            re.IGNORECASE,
        )
        if not m:
            continue
        port_id = int(m.group(1))
        state1 = m.group(2).lower()
        state2 = (m.group(3) or "").lower()
        speed_raw = (m.group(4) or "").lower()
        duplex_raw = (m.group(5) or "").lower()

        port = ports.get(port_id)
        if port is None:
            is_sfp = "sfp" in line.lower()
            port = PortData(
                port_id=port_id,
                if_index=port_id,
                name=f"SFP {port_id}" if is_sfp else f"Port {port_id}",
                is_sfp=is_sfp,
            )
            ports[port_id] = port

        port.oper_up = state1 in ("up", "connected")
        if state2 in ("disabled", "down") or state1 == "disabled":
            port.admin_up = False
        else:
            port.admin_up = True

        if speed_raw and speed_raw not in ("auto", "-", "--"):
            num_m = re.match(r"(\d+(?:\.\d+)?)([mgk]?)", speed_raw)
            if num_m:
                val = float(num_m.group(1))
                unit = num_m.group(2)
                if unit == "g":
                    port.speed_mbps = int(val * 1000)
                elif unit == "k":
                    port.speed_mbps = max(1, int(val / 1000))
                else:
                    port.speed_mbps = int(val)

        if duplex_raw in ("full", "half"):
            port.duplex = duplex_raw


def parse_vlans_output(output: str) -> list[dict[str, Any]]:
    """Parse `show vlan` CLI output into a list of VLAN dicts."""
    vlans: list[dict[str, Any]] = []
    if not output:
        return vlans
    seen: set[int] = set()
    for line in output.splitlines():
        m = re.match(r"^\s*(\d{1,4})\s+([A-Za-z0-9_.-]+)", line)
        if m:
            vid = int(m.group(1))
            name = m.group(2)
            if 1 <= vid <= 4094 and vid not in seen:
                seen.add(vid)
                vlans.append({"id": vid, "name": name})
    return vlans


def _to_mb(value: float, unit: str) -> float:
    u = unit.lower()
    if u == "gb":
        return value * 1024.0
    if u == "kb":
        return value / 1024.0
    if u == "bytes":
        return value / (1024.0 * 1024.0)
    return value
