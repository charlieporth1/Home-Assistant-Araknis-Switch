"""Async SNMP v1/v2c/v3 client for Araknis Networks switches (pysnmp 7.x)."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    Integer32,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    UsmUserData,
    get_cmd,
    set_cmd,
    usmAesCfb128Protocol,
    usmAesCfb256Protocol,
    usmDESPrivProtocol,
    usmHMAC192SHA256AuthProtocol,
    usmHMACMD5AuthProtocol,
    usmHMACSHAAuthProtocol,
    usmNoAuthProtocol,
    usmNoPrivProtocol,
    walk_cmd,
)

from ..const import (
    DEFAULT_MODEL,
    DEFAULT_SNMP_PORT,
    DEFAULT_SNMP_READ_COMMUNITY,
    DEFAULT_SNMP_WRITE_COMMUNITY,
    KNOWN_MODELS,
    OID_DOT1D_BASE_BRIDGE_ADDRESS,
    OID_DOT1D_STP_PROTOCOL_SPEC,
    OID_DOT1Q_PVID,
    OID_DOT1Q_VLAN_STATIC_NAME,
    OID_ENT_PHY_MODEL_NAME,
    OID_ENT_PHY_SENSOR_PRECISION,
    OID_ENT_PHY_SENSOR_TYPE,
    OID_ENT_PHY_SENSOR_VALUE,
    OID_ENT_PHY_SERIAL_NUM,
    OID_ENT_PHY_SW_REV,
    OID_HR_PROCESSOR_LOAD,
    OID_HR_STORAGE_ALLOC_UNITS,
    OID_HR_STORAGE_DESCR,
    OID_HR_STORAGE_SIZE,
    OID_HR_STORAGE_TYPE,
    OID_HR_STORAGE_USED,
    OID_IF_ADMIN_STATUS,
    OID_IF_ALIAS,
    OID_IF_DESCR,
    OID_IF_HC_IN_OCTETS,
    OID_IF_HC_OUT_OCTETS,
    OID_IF_HIGH_SPEED,
    OID_IF_IN_DISCARDS,
    OID_IF_IN_ERRORS,
    OID_IF_IN_OCTETS,
    OID_IF_IN_UCAST_PKTS,
    OID_IF_NAME,
    OID_IF_OPER_STATUS,
    OID_IF_OUT_DISCARDS,
    OID_IF_OUT_ERRORS,
    OID_IF_OUT_OCTETS,
    OID_IF_OUT_UCAST_PKTS,
    OID_IF_SPEED,
    OID_IF_TYPE,
    OID_LLDP_MSG_TX_INTERVAL,
    OID_PETH_MAIN_PSE_CONSUMPTION_POWER,
    OID_PETH_MAIN_PSE_OPER_STATUS,
    OID_PETH_MAIN_PSE_POWER,
    OID_PETH_PSE_PORT_ADMIN_ENABLE,
    OID_PETH_PSE_PORT_DETECTION_STATUS,
    OID_PETH_PSE_PORT_POWER_CLASS,
    OID_PETH_PSE_PORT_POWER_PRIORITY,
    OID_SYS_CONTACT,
    OID_SYS_DESCR,
    OID_SYS_LOCATION,
    OID_SYS_NAME,
    OID_SYS_UPTIME,
    OID_UCD_CPU_IDLE,
    OID_UCD_DSK_PERCENT,
    OID_UCD_MEM_AVAIL_REAL,
    OID_UCD_MEM_BUFFER,
    OID_UCD_MEM_CACHED,
    OID_UCD_MEM_TOTAL_REAL,
    POE_CLASS_NOMINAL_WATTS,
    POE_DETECTION_STATUS,
    POE_PRIORITY_MAP,
    SNMP_AUTH_MD5,
    SNMP_AUTH_NONE,
    SNMP_AUTH_SHA,
    SNMP_AUTH_SHA256,
    SNMP_PRIV_AES,
    SNMP_PRIV_AES256,
    SNMP_PRIV_DES,
    SNMP_PRIV_NONE,
    SNMP_V1,
    SNMP_V2C,
    SNMP_V3,
)
from ..models import PortData, SwitchData, SwitchSettings, SwitchSystemStats
from .base import (
    AraknisClientError,
    AraknisConnectionError,
    AraknisUnsupportedOperationError,
    BaseSwitchClient,
)
from .cli_parsers import parse_firmware_from_text, parse_model_from_text

_LOGGER = logging.getLogger(__name__)

# Ethernet IANAifType values (ethernetCsmacd, gigabitEthernet, fastEther, etc.)
_ETHERNET_IF_TYPES = {6, 62, 69, 117}

_AUTH_MAP = {
    SNMP_AUTH_NONE: usmNoAuthProtocol,
    SNMP_AUTH_MD5: usmHMACMD5AuthProtocol,
    SNMP_AUTH_SHA: usmHMACSHAAuthProtocol,
    SNMP_AUTH_SHA256: usmHMAC192SHA256AuthProtocol,
}

_PRIV_MAP = {
    SNMP_PRIV_NONE: usmNoPrivProtocol,
    SNMP_PRIV_DES: usmDESPrivProtocol,
    SNMP_PRIV_AES: usmAesCfb128Protocol,
    SNMP_PRIV_AES256: usmAesCfb256Protocol,
}


class SnmpSwitchClient(BaseSwitchClient):
    """SNMP v1/v2c/v3 client for Araknis switches."""

    def __init__(
        self,
        host: str,
        port: int = DEFAULT_SNMP_PORT,
        version: str = SNMP_V2C,
        read_community: str = DEFAULT_SNMP_READ_COMMUNITY,
        write_community: str = DEFAULT_SNMP_WRITE_COMMUNITY,
        v3_user: str = "",
        v3_auth_protocol: str = SNMP_AUTH_NONE,
        v3_auth_key: str = "",
        v3_priv_protocol: str = SNMP_PRIV_NONE,
        v3_priv_key: str = "",
        port_count_override: int = 0,
        model_hint: str = DEFAULT_MODEL,
        timeout: int = 8,
    ) -> None:
        super().__init__(host=host, timeout=timeout)
        self.port = port
        self.version = version
        self.read_community = read_community
        self.write_community = write_community or read_community
        self.v3_user = v3_user
        self.v3_auth_protocol = v3_auth_protocol
        self.v3_auth_key = v3_auth_key
        self.v3_priv_protocol = v3_priv_protocol
        self.v3_priv_key = v3_priv_key
        self.port_count_override = port_count_override
        self.model_hint = model_hint
        self._engine = SnmpEngine()
        # Cached port_id -> (if_index, poe_group, poe_port)
        self._port_if_map: dict[int, int] = {}
        self._port_poe_map: dict[int, tuple[int, int]] = {}

    def _auth_data(self, write: bool = False) -> CommunityData | UsmUserData:
        if self.version == SNMP_V3:
            auth_proto = _AUTH_MAP.get(self.v3_auth_protocol, usmNoAuthProtocol)
            priv_proto = _PRIV_MAP.get(self.v3_priv_protocol, usmNoPrivProtocol)
            return UsmUserData(
                userName=self.v3_user,
                authKey=self.v3_auth_key or None,
                privKey=self.v3_priv_key or None,
                authProtocol=auth_proto,
                privProtocol=priv_proto,
            )
        mp_model = 0 if self.version == SNMP_V1 else 1
        community = self.write_community if write else self.read_community
        return CommunityData(community, mpModel=mp_model)

    async def _transport(self) -> UdpTransportTarget:
        return await UdpTransportTarget.create(
            (self.host, self.port), timeout=self.timeout, retries=1
        )

    async def _snmp_get(self, *oids: str) -> dict[str, Any]:
        """Execute an SNMP GET for one or more OIDs."""
        transport = await self._transport()
        var_binds = [ObjectType(ObjectIdentity(oid)) for oid in oids]
        error_indication, error_status, _error_index, result_binds = await get_cmd(
            self._engine,
            self._auth_data(write=False),
            transport,
            ContextData(),
            *var_binds,
        )
        if error_indication:
            raise AraknisConnectionError(f"SNMP GET failed: {error_indication}")
        if error_status:
            _LOGGER.debug("SNMP GET error_status=%s for %s", error_status.prettyPrint(), oids)
            return {}

        results: dict[str, Any] = {}
        for oid_obj, val_obj in result_binds:
            val_str = val_obj.prettyPrint()
            if val_str in ("No Such Object currently exists at this OID", "No Such Instance currently exists at this OID", ""):
                continue
            results[str(oid_obj)] = val_obj
        return results

    async def _snmp_walk(self, base_oid: str) -> dict[str, Any]:
        """Walk an SNMP subtree and return {suffix: raw_value}."""
        transport = await self._transport()
        results: dict[str, Any] = {}
        prefix = base_oid.lstrip(".") + "."
        try:
            async for (
                error_indication,
                error_status,
                _error_index,
                var_binds,
            ) in walk_cmd(
                self._engine,
                self._auth_data(write=False),
                transport,
                ContextData(),
                ObjectType(ObjectIdentity(base_oid)),
                lexicographicMode=False,
            ):
                if error_indication:
                    _LOGGER.debug("SNMP walk %s error: %s", base_oid, error_indication)
                    break
                if error_status:
                    break
                for oid_obj, val_obj in var_binds:
                    oid_str = str(oid_obj).lstrip(".")
                    if not oid_str.startswith(prefix):
                        continue
                    suffix = oid_str[len(prefix):]
                    results[suffix] = val_obj
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("SNMP walk %s exception: %s", base_oid, err)
        return results

    async def _snmp_set_int(self, oid: str, value: int) -> None:
        """Execute an SNMP SET with an Integer32 value."""
        transport = await self._transport()
        error_indication, error_status, _error_index, _var_binds = await set_cmd(
            self._engine,
            self._auth_data(write=True),
            transport,
            ContextData(),
            ObjectType(ObjectIdentity(oid), Integer32(value)),
        )
        if error_indication:
            raise AraknisConnectionError(f"SNMP SET {oid}={value} failed: {error_indication}")
        if error_status:
            raise AraknisClientError(
                f"SNMP SET {oid}={value} rejected by switch: {error_status.prettyPrint()} "
                "(verify SNMP write community or SNMPv3 write permissions)"
            )

    async def async_test_connection(self) -> dict[str, str]:
        """Verify SNMP connectivity and return system identity."""
        res = await self._snmp_get(OID_SYS_DESCR, OID_SYS_NAME, OID_SYS_UPTIME)
        if not res:
            raise AraknisConnectionError(
                f"No SNMP response from {self.host}:{self.port}"
            )
        sys_descr = str(res.get(OID_SYS_DESCR, ""))
        sys_name = str(res.get(OID_SYS_NAME, "")) or self.host
        model = parse_model_from_text(sys_descr) or parse_model_from_text(sys_name) or self.model_hint
        firmware = parse_firmware_from_text(sys_descr) or "Unknown"

        mac = ""
        bridge_res = await self._snmp_get(OID_DOT1D_BASE_BRIDGE_ADDRESS)
        if OID_DOT1D_BASE_BRIDGE_ADDRESS in bridge_res:
            mac = _format_mac(bridge_res[OID_DOT1D_BASE_BRIDGE_ADDRESS])

        return {
            "hostname": sys_name,
            "model": model,
            "firmware": firmware,
            "mac": mac,
            "sys_descr": sys_descr,
        }

    async def async_fetch_data(self) -> SwitchData:
        """Fetch full telemetry snapshot via SNMP."""
        sys_vals = await self._snmp_get(
            OID_SYS_DESCR,
            OID_SYS_UPTIME,
            OID_SYS_CONTACT,
            OID_SYS_NAME,
            OID_SYS_LOCATION,
            OID_DOT1D_BASE_BRIDGE_ADDRESS,
            OID_DOT1D_STP_PROTOCOL_SPEC,
        )
        if not sys_vals:
            raise AraknisConnectionError(
                f"Switch {self.host} did not respond to SNMP GET"
            )

        sys_descr = str(sys_vals.get(OID_SYS_DESCR, ""))
        sys_name = str(sys_vals.get(OID_SYS_NAME, "")) or self.host
        model = (
            parse_model_from_text(sys_descr)
            or parse_model_from_text(sys_name)
            or self.model_hint
            or DEFAULT_MODEL
        )
        firmware = parse_firmware_from_text(sys_descr) or "Unknown"
        mac = (
            _format_mac(sys_vals[OID_DOT1D_BASE_BRIDGE_ADDRESS])
            if OID_DOT1D_BASE_BRIDGE_ADDRESS in sys_vals
            else ""
        )

        stp_spec = _safe_int(sys_vals.get(OID_DOT1D_STP_PROTOCOL_SPEC))
        stp_enabled = stp_spec is not None and stp_spec > 1
        stp_mode = {1: "unknown", 2: "decLb100", 3: "ieee8021d (STP/RSTP)"}.get(
            stp_spec or 0, ""
        )

        settings = SwitchSettings(
            hostname=sys_name,
            model=model,
            firmware_version=firmware,
            ip_address=self.host,
            mac_address=mac,
            sys_descr=sys_descr,
            location=str(sys_vals.get(OID_SYS_LOCATION, "")),
            contact=str(sys_vals.get(OID_SYS_CONTACT, "")),
            management_protocol="snmp",
            snmp_version=f"v{self.version}",
            stp_enabled=stp_enabled,
            stp_mode=stp_mode,
        )

        uptime_ticks = _safe_int(sys_vals.get(OID_SYS_UPTIME)) or 0
        stats = SwitchSystemStats(uptime_seconds=int(uptime_ticks / 100))

        # Fetch ENTITY-MIB metadata (firmware, serial, model) & LLDP status
        await self._fetch_entity_and_lldp(settings)

        # Walk interfaces
        ports = await self._fetch_ports()

        # Walk PoE (RFC 3621 POWER-ETHERNET-MIB)
        await self._fetch_poe(ports, settings, stats)

        # Walk VLANs
        vlan_names = await self._snmp_walk(OID_DOT1Q_VLAN_STATIC_NAME)
        if vlan_names:
            settings.vlans = [
                {"id": int(vid), "name": str(name)}
                for vid, name in sorted(vlan_names.items(), key=lambda x: _sort_key(x[0]))
                if vid.isdigit()
            ]
        pvids = await self._snmp_walk(OID_DOT1Q_PVID)
        for idx_str, pvid_val in pvids.items():
            if idx_str.isdigit():
                p_id = int(idx_str)
                if p_id in ports:
                    ports[p_id].vlan = _safe_int(pvid_val)

        # Fetch CPU / RAM / Disk (HOST-RESOURCES-MIB + UCD-SNMP-MIB fallback)
        await self._fetch_system_resources(stats)

        # Fetch Temperature (ENTITY-SENSOR-MIB)
        await self._fetch_temperature(stats)

        return SwitchData(
            host=self.host,
            available=True,
            settings=settings,
            stats=stats,
            ports=ports,
            last_poll_ts=time.monotonic(),
        )

    async def _fetch_ports(self) -> dict[int, PortData]:
        """Walk IF-MIB and ifXTable to construct physical PortData objects."""
        if_descr = await self._snmp_walk(OID_IF_DESCR)
        if_type = await self._snmp_walk(OID_IF_TYPE)
        if_name = await self._snmp_walk(OID_IF_NAME)
        if_alias = await self._snmp_walk(OID_IF_ALIAS)
        if_admin = await self._snmp_walk(OID_IF_ADMIN_STATUS)
        if_oper = await self._snmp_walk(OID_IF_OPER_STATUS)
        if_speed = await self._snmp_walk(OID_IF_SPEED)
        if_high_speed = await self._snmp_walk(OID_IF_HIGH_SPEED)
        if_hc_in = await self._snmp_walk(OID_IF_HC_IN_OCTETS)
        if_hc_out = await self._snmp_walk(OID_IF_HC_OUT_OCTETS)
        if_in = await self._snmp_walk(OID_IF_IN_OCTETS)
        if_out = await self._snmp_walk(OID_IF_OUT_OCTETS)
        if_in_pkts = await self._snmp_walk(OID_IF_IN_UCAST_PKTS)
        if_out_pkts = await self._snmp_walk(OID_IF_OUT_UCAST_PKTS)
        if_in_err = await self._snmp_walk(OID_IF_IN_ERRORS)
        if_out_err = await self._snmp_walk(OID_IF_OUT_ERRORS)
        if_in_disc = await self._snmp_walk(OID_IF_IN_DISCARDS)
        if_out_disc = await self._snmp_walk(OID_IF_OUT_DISCARDS)

        candidate_indices: list[int] = []
        all_indices = sorted(
            {int(k) for k in if_descr.keys() if k.isdigit()}
            | {int(k) for k in if_admin.keys() if k.isdigit()}
        )

        for idx in all_indices:
            key = str(idx)
            itype = _safe_int(if_type.get(key))
            descr = str(if_descr.get(key, "")).lower()
            name = str(if_name.get(key, "")).lower()

            # Filter out non-physical interfaces (loopback, VLAN SVIs, LAG/trunk, CPU)
            if any(
                skip in descr or skip in name
                for skip in ("vlan", "loopback", "null", "cpu", "lag", "trunk", "po1", "mgmt")
            ):
                continue
            if itype is not None and itype not in _ETHERNET_IF_TYPES:
                continue
            candidate_indices.append(idx)

        if self.port_count_override > 0:
            candidate_indices = candidate_indices[: self.port_count_override]

        ports: dict[int, PortData] = {}
        self._port_if_map.clear()

        for port_num, if_idx in enumerate(candidate_indices, start=1):
            key = str(if_idx)
            raw_name = str(if_name.get(key) or if_descr.get(key) or f"Port {port_num}")
            is_sfp = "sfp" in raw_name.lower() or "fiber" in raw_name.lower()
            alias = str(if_alias.get(key, "")).strip()
            if not alias and " - " in raw_name:
                alias = raw_name.split(" - ", 1)[1].strip()

            high_spd = _safe_int(if_high_speed.get(key))
            low_spd = _safe_int(if_speed.get(key))
            if high_spd is not None and high_spd > 0:
                speed_mbps = high_spd
            elif low_spd is not None and low_spd > 0:
                speed_mbps = int(low_spd / 1_000_000)
            else:
                speed_mbps = 0

            in_octets = _safe_int(if_hc_in.get(key))
            if in_octets is None:
                in_octets = _safe_int(if_in.get(key)) or 0
            out_octets = _safe_int(if_hc_out.get(key))
            if out_octets is None:
                out_octets = _safe_int(if_out.get(key)) or 0

            admin_val = _safe_int(if_admin.get(key))
            oper_val = _safe_int(if_oper.get(key))

            ports[port_num] = PortData(
                port_id=port_num,
                if_index=if_idx,
                name=raw_name,
                alias=alias,
                is_sfp=is_sfp,
                admin_up=(admin_val == 1) if admin_val is not None else True,
                oper_up=(oper_val == 1) if oper_val is not None else False,
                speed_mbps=speed_mbps,
                in_octets=in_octets,
                out_octets=out_octets,
                in_packets=_safe_int(if_in_pkts.get(key)) or 0,
                out_packets=_safe_int(if_out_pkts.get(key)) or 0,
                in_errors=_safe_int(if_in_err.get(key)) or 0,
                out_errors=_safe_int(if_out_err.get(key)) or 0,
                in_discards=_safe_int(if_in_disc.get(key)) or 0,
                out_discards=_safe_int(if_out_disc.get(key)) or 0,
            )
            self._port_if_map[port_num] = if_idx

        return ports

    async def _fetch_poe(
        self,
        ports: dict[int, PortData],
        settings: SwitchSettings,
        stats: SwitchSystemStats,
    ) -> None:
        """Walk POWER-ETHERNET-MIB (RFC 3621) for switch & per-port PoE telemetry."""
        main_power = await self._snmp_walk(OID_PETH_MAIN_PSE_POWER)
        main_status = await self._snmp_walk(OID_PETH_MAIN_PSE_OPER_STATUS)
        main_consumed = await self._snmp_walk(OID_PETH_MAIN_PSE_CONSUMPTION_POWER)

        poe_admin = await self._snmp_walk(OID_PETH_PSE_PORT_ADMIN_ENABLE)
        poe_detect = await self._snmp_walk(OID_PETH_PSE_PORT_DETECTION_STATUS)
        poe_prio = await self._snmp_walk(OID_PETH_PSE_PORT_POWER_PRIORITY)
        poe_class = await self._snmp_walk(OID_PETH_PSE_PORT_POWER_CLASS)

        if main_power:
            first_val = next(iter(main_power.values()))
            stats.poe_budget_w = float(_safe_int(first_val) or 0)
            settings.poe_budget_w = stats.poe_budget_w
        elif poe_admin and settings.model in KNOWN_MODELS:
            stats.poe_budget_w = float(KNOWN_MODELS[settings.model]["poe_budget_w"])
            settings.poe_budget_w = stats.poe_budget_w

        if main_consumed:
            first_val = next(iter(main_consumed.values()))
            stats.poe_consumption_w = float(_safe_int(first_val) or 0)

        if main_status:
            code = _safe_int(next(iter(main_status.values()))) or 0
            stats.poe_oper_status = {1: "on", 2: "off", 3: "faulty"}.get(code, "unknown")

        self._port_poe_map.clear()
        delivering_ports: list[PortData] = []

        for suffix, admin_val in poe_admin.items():
            # Suffix is "<groupIndex>.<portIndex>" e.g., "1.1", "1.2", ...
            parts = suffix.split(".")
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                continue
            grp_idx, poe_port_idx = int(parts[0]), int(parts[1])
            port = ports.get(poe_port_idx)
            if port is None:
                continue

            port.poe_capable = True
            port.poe_group_index = grp_idx
            port.poe_port_index = poe_port_idx
            port.poe_enabled = (_safe_int(admin_val) == 1)

            det_code = _safe_int(poe_detect.get(suffix)) or 1
            port.poe_status = POE_DETECTION_STATUS.get(det_code, "unknown")

            prio_code = _safe_int(poe_prio.get(suffix)) or 3
            port.poe_priority = POE_PRIORITY_MAP.get(prio_code, "low")

            cls_code = _safe_int(poe_class.get(suffix)) or 0
            port.poe_class = f"Class {cls_code - 1}" if cls_code >= 1 else "unknown"

            self._port_poe_map[port.port_id] = (grp_idx, poe_port_idx)

            if port.poe_status == "delivering_power":
                delivering_ports.append(port)

        # If switch reports total consumption but RFC 3621 doesn't provide per-port watts,
        # estimate proportional per-port draw from class weights so the UI stays informative.
        if delivering_ports and stats.poe_consumption_w > 0:
            if all(p.poe_power_w == 0.0 for p in delivering_ports):
                weights = [
                    POE_CLASS_NOMINAL_WATTS.get(
                        _parse_class_num(p.poe_class), 7.0
                    )
                    for p in delivering_ports
                ]
                total_weight = sum(weights) or len(delivering_ports)
                for p, w in zip(delivering_ports, weights):
                    p.poe_power_w = round(
                        stats.poe_consumption_w * (w / total_weight), 2
                    )

    async def _fetch_system_resources(self, stats: SwitchSystemStats) -> None:
        """Fetch CPU, RAM, and Disk/Flash usage via HOST-RESOURCES-MIB or UCD-SNMP-MIB."""
        # CPU via hrProcessorLoad
        cpu_loads = await self._snmp_walk(OID_HR_PROCESSOR_LOAD)
        if cpu_loads:
            vals = [_safe_int(v) for v in cpu_loads.values()]
            valid = [v for v in vals if v is not None]
            if valid:
                stats.cpu_percent = round(sum(valid) / len(valid), 1)
        else:
            ucd_cpu = await self._snmp_get(OID_UCD_CPU_IDLE)
            if OID_UCD_CPU_IDLE in ucd_cpu:
                idle = _safe_int(ucd_cpu[OID_UCD_CPU_IDLE])
                if idle is not None:
                    stats.cpu_percent = round(max(0.0, 100.0 - idle), 1)

        # RAM & Disk via hrStorageTable
        st_types = await self._snmp_walk(OID_HR_STORAGE_TYPE)
        st_descrs = await self._snmp_walk(OID_HR_STORAGE_DESCR)
        st_units = await self._snmp_walk(OID_HR_STORAGE_ALLOC_UNITS)
        st_sizes = await self._snmp_walk(OID_HR_STORAGE_SIZE)
        st_used = await self._snmp_walk(OID_HR_STORAGE_USED)

        for idx, descr_val in st_descrs.items():
            descr = str(descr_val).lower()
            stype = str(st_types.get(idx, ""))
            units = _safe_int(st_units.get(idx)) or 1
            size = _safe_int(st_sizes.get(idx)) or 0
            used = _safe_int(st_used.get(idx)) or 0
            if size <= 0:
                continue

            total_mb = round((size * units) / (1024 * 1024), 1)
            used_mb = round((used * units) / (1024 * 1024), 1)
            pct = round((used / size) * 100.0, 1)

            # hrStorageRam = 1.3.6.1.2.1.25.2.1.2
            if (
                stype.endswith(".25.2.1.2")
                or "physical memory" in descr
                or descr in ("ram", "memory", "main memory")
            ) and stats.ram_percent is None:
                stats.ram_percent = pct
                stats.ram_used_mb = used_mb
                stats.ram_total_mb = total_mb
            # hrStorageFixedDisk = .4 or hrStorageFlashMemory = .9
            elif (
                stype.endswith(".25.2.1.4")
                or stype.endswith(".25.2.1.9")
                or "flash" in descr
                or descr == "/"
            ) and stats.disk_percent is None:
                stats.disk_percent = pct
                stats.disk_used_mb = used_mb
                stats.disk_total_mb = total_mb

        # Fallback RAM via UCD-SNMP-MIB
        if stats.ram_percent is None:
            mem = await self._snmp_get(
                OID_UCD_MEM_TOTAL_REAL,
                OID_UCD_MEM_AVAIL_REAL,
                OID_UCD_MEM_BUFFER,
                OID_UCD_MEM_CACHED,
            )
            total_k = _safe_int(mem.get(OID_UCD_MEM_TOTAL_REAL)) or 0
            avail_k = _safe_int(mem.get(OID_UCD_MEM_AVAIL_REAL)) or 0
            buf_k = _safe_int(mem.get(OID_UCD_MEM_BUFFER)) or 0
            cache_k = _safe_int(mem.get(OID_UCD_MEM_CACHED)) or 0
            if total_k > 0:
                used_k = max(0, total_k - avail_k - buf_k - cache_k)
                stats.ram_total_mb = round(total_k / 1024.0, 1)
                stats.ram_used_mb = round(used_k / 1024.0, 1)
                stats.ram_percent = round((used_k / total_k) * 100.0, 1)

        # Fallback Disk via UCD-SNMP-MIB
        if stats.disk_percent is None:
            dsk = await self._snmp_walk(OID_UCD_DSK_PERCENT)
            if dsk:
                first_pct = _safe_int(next(iter(dsk.values())))
                if first_pct is not None:
                    stats.disk_percent = float(first_pct)

    async def _fetch_entity_and_lldp(self, settings: SwitchSettings) -> None:
        """Fetch firmware, serial number, model from ENTITY-MIB and LLDP status."""
        sw_revs = await self._snmp_walk(OID_ENT_PHY_SW_REV)
        for val in sw_revs.values():
            s = str(val).strip()
            if s:
                settings.firmware_version = s
                break

        serials = await self._snmp_walk(OID_ENT_PHY_SERIAL_NUM)
        for val in serials.values():
            s = str(val).strip()
            if s:
                settings.serial_number = s
                break

        models = await self._snmp_walk(OID_ENT_PHY_MODEL_NAME)
        for val in models.values():
            s = str(val).strip()
            if s:
                settings.model = s
                break

        try:
            lldp = await self._snmp_get(OID_LLDP_MSG_TX_INTERVAL)
            if OID_LLDP_MSG_TX_INTERVAL in lldp:
                settings.lldp_enabled = True
        except AraknisClientError:
            pass

    async def _fetch_temperature(self, stats: SwitchSystemStats) -> None:
        """Fetch switch temperature from ENTITY-SENSOR-MIB if exposed."""
        types = await self._snmp_walk(OID_ENT_PHY_SENSOR_TYPE)
        if not types:
            return
        values = await self._snmp_walk(OID_ENT_PHY_SENSOR_VALUE)
        precisions = await self._snmp_walk(OID_ENT_PHY_SENSOR_PRECISION)
        for idx, tval in types.items():
            # EntitySensorDataType celsius = 8
            if _safe_int(tval) == 8 and idx in values:
                raw = _safe_int(values[idx])
                prec = _safe_int(precisions.get(idx)) or 0
                if raw is not None:
                    stats.temperature_c = round(raw / (10**prec), 1)
                    break

    async def async_set_port_admin(self, port_id: int, enabled: bool) -> None:
        """Toggle port admin status via IF-MIB::ifAdminStatus."""
        if_index = self._port_if_map.get(port_id, port_id)
        oid = f"{OID_IF_ADMIN_STATUS}.{if_index}"
        await self._snmp_set_int(oid, 1 if enabled else 2)

    async def async_set_poe_enabled(self, port_id: int, enabled: bool) -> None:
        """Toggle PoE port admin state via POWER-ETHERNET-MIB::pethPsePortAdminEnable."""
        grp_idx, poe_port_idx = self._port_poe_map.get(port_id, (1, port_id))
        oid = f"{OID_PETH_PSE_PORT_ADMIN_ENABLE}.{grp_idx}.{poe_port_idx}"
        await self._snmp_set_int(oid, 1 if enabled else 2)

    async def async_reboot(self) -> None:
        """SNMP standard MIBs do not define a universal reboot OID for Araknis switches."""
        raise AraknisUnsupportedOperationError(
            "Switch reboot is not supported over SNMP-only mode on Araknis AN-310 switches. "
            "Configure 'SNMP + SSH' or 'SNMP + Telnet' hybrid mode in the integration options to enable remote reboot."
        )

    async def async_close(self) -> None:
        """Release SNMP transport dispatcher resources."""
        try:
            self._engine.close_dispatcher()
        except Exception:  # noqa: BLE001
            pass


def _safe_int(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        m = re.search(r"-?\d+", str(val))
        return int(m.group(0)) if m else None


def _format_mac(val: Any) -> str:
    try:
        raw = bytes(val)
        if len(raw) == 6:
            return ":".join(f"{b:02X}" for b in raw)
    except Exception:  # noqa: BLE001
        pass
    s = str(val).strip()
    if s.startswith("0x") and len(s) == 14:
        hex_str = s[2:].upper()
        return ":".join(hex_str[i : i + 2] for i in range(0, 12, 2))
    return s


def _sort_key(val: str) -> tuple[int, str]:
    return (int(val), val) if val.isdigit() else (999999, val)


def _parse_class_num(cls_str: str) -> int:
    m = re.search(r"(\d+)", cls_str)
    return int(m.group(1)) + 1 if m else 1
