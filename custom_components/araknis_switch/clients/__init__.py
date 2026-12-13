"""Protocol clients for Araknis Networks switches."""

from __future__ import annotations

from .base import AraknisClientError, AraknisConnectionError, BaseSwitchClient
from .hybrid_client import HybridSwitchClient
from .snmp_client import SnmpSwitchClient
from .ssh_client import SshSwitchClient
from .telnet_client import TelnetSwitchClient

__all__ = [
    "AraknisClientError",
    "AraknisConnectionError",
    "BaseSwitchClient",
    "HybridSwitchClient",
    "SnmpSwitchClient",
    "SshSwitchClient",
    "TelnetSwitchClient",
]
