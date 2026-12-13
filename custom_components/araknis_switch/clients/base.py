"""Base client interface and shared telemetry calculations."""

from __future__ import annotations

from abc import ABC, abstractmethod
import time

from ..models import PortData, SwitchData


class AraknisClientError(Exception):
    """Base exception for Araknis switch client errors."""


class AraknisConnectionError(AraknisClientError):
    """Raised when the switch cannot be reached or authenticated."""


class AraknisUnsupportedOperationError(AraknisClientError):
    """Raised when an operation is not supported by the active protocol."""


def compute_bandwidth_and_aggregates(
    current: SwitchData,
    previous: SwitchData | None,
) -> SwitchData:
    """Compute per-port bandwidth rates from counter deltas and roll up switch totals."""
    now = current.last_poll_ts or time.monotonic()
    elapsed = 0.0
    if previous is not None and previous.last_poll_ts > 0:
        elapsed = now - previous.last_poll_ts

    total_rx_bps = 0.0
    total_tx_bps = 0.0
    active_ports = 0
    disabled_ports = 0
    poe_active_ports = 0
    total_errors = 0
    total_discards = 0
    sum_port_poe_w = 0.0

    for port_id, port in current.ports.items():
        if not port.admin_up:
            disabled_ports += 1
        elif port.oper_up:
            active_ports += 1

        if port.poe_capable and (
            port.poe_status == "delivering_power" or port.poe_power_w > 0
        ):
            poe_active_ports += 1
            sum_port_poe_w += port.poe_power_w

        total_errors += port.total_errors
        total_discards += port.total_discards

        # Compute bandwidth if not already provided directly by the client
        if elapsed > 0.5 and previous is not None and port_id in previous.ports:
            prev_port: PortData = previous.ports[port_id]
            if port.rx_bps == 0.0 and port.in_octets >= 0 and prev_port.in_octets >= 0:
                delta_in = _counter_delta(prev_port.in_octets, port.in_octets)
                port.rx_bps = (delta_in * 8.0) / elapsed
            if port.tx_bps == 0.0 and port.out_octets >= 0 and prev_port.out_octets >= 0:
                delta_out = _counter_delta(prev_port.out_octets, port.out_octets)
                port.tx_bps = (delta_out * 8.0) / elapsed

        port.rx_mbps = round(port.rx_bps / 1_000_000.0, 3)
        port.tx_mbps = round(port.tx_bps / 1_000_000.0, 3)
        port.total_mbps = round((port.rx_bps + port.tx_bps) / 1_000_000.0, 3)

        total_rx_bps += port.rx_bps
        total_tx_bps += port.tx_bps

    stats = current.stats
    stats.total_ports = len(current.ports)
    stats.active_ports = active_ports
    stats.disabled_ports = disabled_ports
    stats.poe_active_ports = poe_active_ports
    stats.total_errors = total_errors
    stats.total_discards = total_discards

    stats.total_rx_bps = total_rx_bps
    stats.total_tx_bps = total_tx_bps
    stats.total_rx_mbps = round(total_rx_bps / 1_000_000.0, 3)
    stats.total_tx_mbps = round(total_tx_bps / 1_000_000.0, 3)
    stats.total_bandwidth_mbps = round(
        (total_rx_bps + total_tx_bps) / 1_000_000.0, 3
    )

    # Reconcile PoE totals
    if stats.poe_consumption_w <= 0 and sum_port_poe_w > 0:
        stats.poe_consumption_w = round(sum_port_poe_w, 2)
    if stats.poe_budget_w <= 0 and current.settings.poe_budget_w > 0:
        stats.poe_budget_w = current.settings.poe_budget_w
    if stats.poe_budget_w > 0:
        stats.poe_utilization_percent = round(
            min(100.0, (stats.poe_consumption_w / stats.poe_budget_w) * 100.0), 1
        )
        stats.poe_available_w = round(
            max(0.0, stats.poe_budget_w - stats.poe_consumption_w), 2
        )
    else:
        stats.poe_utilization_percent = 0.0
        stats.poe_available_w = 0.0

    return current


def _counter_delta(prev: int, curr: int) -> int:
    """Calculate counter delta safely handling 32-bit/64-bit wraparound or resets."""
    if curr >= prev:
        return curr - prev
    # 32-bit wraparound
    if prev < 2**32:
        wrap = (2**32 - prev) + curr
        # Guard against reboot counter reset masquerading as huge wrap
        if wrap < 2**31:
            return wrap
        return curr
    # 64-bit wraparound or counter reset
    return 0


class BaseSwitchClient(ABC):
    """Abstract base class for Araknis switch protocol clients."""

    def __init__(self, host: str, timeout: int = 8) -> None:
        self.host = host
        self.timeout = timeout

    @abstractmethod
    async def async_test_connection(self) -> dict[str, str]:
        """Verify connectivity and return basic switch identity info."""

    @abstractmethod
    async def async_fetch_data(self) -> SwitchData:
        """Fetch full switch snapshot (settings, stats, ports)."""

    @abstractmethod
    async def async_set_port_admin(self, port_id: int, enabled: bool) -> None:
        """Enable or disable a switch port."""

    @abstractmethod
    async def async_set_poe_enabled(self, port_id: int, enabled: bool) -> None:
        """Enable or disable PoE delivery on a switch port."""

    @abstractmethod
    async def async_reboot(self) -> None:
        """Reboot the switch."""

    async def async_close(self) -> None:
        """Clean up any persistent connections/resources."""
