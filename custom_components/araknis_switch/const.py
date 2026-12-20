"""Constants for the Araknis Networks Switch integration."""

from __future__ import annotations

DOMAIN = "araknis_switch"
MANUFACTURER = "Araknis Networks"
DEFAULT_MODEL = "AN-310-SW-8"

# Frontend card static path
FRONTEND_SCRIPT_URL = "/araknis_switch/araknis-switch-card.js"
FRONTEND_DIR = "frontend"
FRONTEND_SCRIPT_FILE = "araknis-switch-card.js"

# Protocol options
PROTOCOL_SNMP = "snmp"
PROTOCOL_SSH = "ssh"
PROTOCOL_TELNET = "telnet"
PROTOCOL_SNMP_SSH = "snmp_ssh"
PROTOCOL_SNMP_TELNET = "snmp_telnet"

PROTOCOLS = [
    PROTOCOL_SNMP,
    PROTOCOL_SNMP_SSH,
    PROTOCOL_SNMP_TELNET,
    PROTOCOL_SSH,
    PROTOCOL_TELNET,
]

# SNMP versions
SNMP_V1 = "1"
SNMP_V2C = "2c"
SNMP_V3 = "3"
SNMP_VERSIONS = [SNMP_V2C, SNMP_V3, SNMP_V1]

# SNMPv3 auth/priv protocols
SNMP_AUTH_NONE = "none"
SNMP_AUTH_MD5 = "md5"
SNMP_AUTH_SHA = "sha"
SNMP_AUTH_SHA256 = "sha256"
SNMP_AUTH_PROTOCOLS = [SNMP_AUTH_NONE, SNMP_AUTH_MD5, SNMP_AUTH_SHA, SNMP_AUTH_SHA256]

SNMP_PRIV_NONE = "none"
SNMP_PRIV_DES = "des"
SNMP_PRIV_AES = "aes"
SNMP_PRIV_AES256 = "aes256"
SNMP_PRIV_PROTOCOLS = [SNMP_PRIV_NONE, SNMP_PRIV_DES, SNMP_PRIV_AES, SNMP_PRIV_AES256]

# Config keys
CONF_PROTOCOL = "protocol"
CONF_SNMP_PORT = "snmp_port"
CONF_SNMP_VERSION = "snmp_version"
CONF_SNMP_READ_COMMUNITY = "snmp_read_community"
CONF_SNMP_WRITE_COMMUNITY = "snmp_write_community"
CONF_SNMP_V3_USER = "snmp_v3_user"
CONF_SNMP_V3_AUTH_PROTOCOL = "snmp_v3_auth_protocol"
CONF_SNMP_V3_AUTH_KEY = "snmp_v3_auth_key"
CONF_SNMP_V3_PRIV_PROTOCOL = "snmp_v3_priv_protocol"
CONF_SNMP_V3_PRIV_KEY = "snmp_v3_priv_key"
CONF_CLI_PORT = "cli_port"
CONF_CLI_USERNAME = "cli_username"
CONF_CLI_PASSWORD = "cli_password"
CONF_CLI_ENABLE_PASSWORD = "cli_enable_password"
CONF_POLL_INTERVAL = "poll_interval"
CONF_POE_CYCLE_DELAY = "poe_cycle_delay"
CONF_PORT_COUNT = "port_count"
CONF_MODEL = "model"

# Defaults
DEFAULT_SNMP_PORT = 161
DEFAULT_SSH_PORT = 22
DEFAULT_TELNET_PORT = 23
DEFAULT_SNMP_READ_COMMUNITY = "public"
DEFAULT_SNMP_WRITE_COMMUNITY = "private"
DEFAULT_POLL_INTERVAL = 30
DEFAULT_POE_CYCLE_DELAY = 5
DEFAULT_TIMEOUT = 8
DEFAULT_PORT_COUNT = 0  # 0 = auto-detect

# Service names
SERVICE_REBOOT = "reboot_switch"
SERVICE_CYCLE_POE = "cycle_poe_port"
SERVICE_SET_PORT = "set_port_state"
SERVICE_SET_POE = "set_poe_state"
SERVICE_REFRESH = "refresh"

# Known Araknis models and default PoE budgets / port counts
KNOWN_MODELS: dict[str, dict[str, int]] = {
    "AN-310-SW-8": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-310-SW-R-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-310-SW-F-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-310-SW-R-8": {"ports": 10, "poe_ports": 0, "poe_budget_w": 0},
    "AN-310-SW-R-16-POE": {"ports": 18, "poe_ports": 16, "poe_budget_w": 250},
    "AN-310-SW-F-16-POE": {"ports": 18, "poe_ports": 16, "poe_budget_w": 250},
    "AN-310-SW-R-24-POE": {"ports": 26, "poe_ports": 24, "poe_budget_w": 370},
    "AN-310-SW-F-24-POE": {"ports": 26, "poe_ports": 24, "poe_budget_w": 370},
    "AN-210-SW-R-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-210-SW-F-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-220-SW-R-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
    "AN-520-SW-R-8-POE": {"ports": 10, "poe_ports": 8, "poe_budget_w": 130},
}

# Standard SNMP OIDs
# SNMPv2-MIB (System)
OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
OID_SYS_CONTACT = "1.3.6.1.2.1.1.4.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
OID_SYS_LOCATION = "1.3.6.1.2.1.1.6.0"

# IF-MIB (Interfaces)
OID_IF_NUMBER = "1.3.6.1.2.1.2.1.0"
OID_IF_INDEX = "1.3.6.1.2.1.2.2.1.1"
OID_IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
OID_IF_TYPE = "1.3.6.1.2.1.2.2.1.3"
OID_IF_SPEED = "1.3.6.1.2.1.2.2.1.5"
OID_IF_PHYS_ADDRESS = "1.3.6.1.2.1.2.2.1.6"
OID_IF_ADMIN_STATUS = "1.3.6.1.2.1.2.2.1.7"
OID_IF_OPER_STATUS = "1.3.6.1.2.1.2.2.1.8"
OID_IF_IN_OCTETS = "1.3.6.1.2.1.2.2.1.10"
OID_IF_IN_UCAST_PKTS = "1.3.6.1.2.1.2.2.1.11"
OID_IF_IN_DISCARDS = "1.3.6.1.2.1.2.2.1.13"
OID_IF_IN_ERRORS = "1.3.6.1.2.1.2.2.1.14"
OID_IF_OUT_OCTETS = "1.3.6.1.2.1.2.2.1.16"
OID_IF_OUT_UCAST_PKTS = "1.3.6.1.2.1.2.2.1.17"
OID_IF_OUT_DISCARDS = "1.3.6.1.2.1.2.2.1.19"
OID_IF_OUT_ERRORS = "1.3.6.1.2.1.2.2.1.20"

# IF-MIB::ifXTable (64-bit counters & aliases)
OID_IF_NAME = "1.3.6.1.2.1.31.1.1.1.1"
OID_IF_HC_IN_OCTETS = "1.3.6.1.2.1.31.1.1.1.6"
OID_IF_HC_OUT_OCTETS = "1.3.6.1.2.1.31.1.1.1.10"
OID_IF_HIGH_SPEED = "1.3.6.1.2.1.31.1.1.1.15"
OID_IF_ALIAS = "1.3.6.1.2.1.31.1.1.1.18"

# POWER-ETHERNET-MIB (RFC 3621)
OID_PETH_PSE_PORT_ADMIN_ENABLE = "1.3.6.1.2.1.105.1.1.1.3"
OID_PETH_PSE_PORT_DETECTION_STATUS = "1.3.6.1.2.1.105.1.1.1.6"
OID_PETH_PSE_PORT_POWER_PRIORITY = "1.3.6.1.2.1.105.1.1.1.7"
OID_PETH_PSE_PORT_POWER_CLASS = "1.3.6.1.2.1.105.1.1.1.10"
OID_PETH_MAIN_PSE_POWER = "1.3.6.1.2.1.105.1.3.1.1.2"
OID_PETH_MAIN_PSE_OPER_STATUS = "1.3.6.1.2.1.105.1.3.1.1.3"
OID_PETH_MAIN_PSE_CONSUMPTION_POWER = "1.3.6.1.2.1.105.1.3.1.1.4"

# HOST-RESOURCES-MIB (CPU / RAM / Storage)
OID_HR_STORAGE_TYPE = "1.3.6.1.2.1.25.2.3.1.2"
OID_HR_STORAGE_DESCR = "1.3.6.1.2.1.25.2.3.1.3"
OID_HR_STORAGE_ALLOC_UNITS = "1.3.6.1.2.1.25.2.3.1.4"
OID_HR_STORAGE_SIZE = "1.3.6.1.2.1.25.2.3.1.5"
OID_HR_STORAGE_USED = "1.3.6.1.2.1.25.2.3.1.6"
OID_HR_PROCESSOR_LOAD = "1.3.6.1.2.1.25.3.3.1.2"

# UCD-SNMP-MIB (Fallback CPU / RAM / Disk)
OID_UCD_CPU_IDLE = "1.3.6.1.4.1.2021.11.11.0"
OID_UCD_MEM_TOTAL_REAL = "1.3.6.1.4.1.2021.4.5.0"
OID_UCD_MEM_AVAIL_REAL = "1.3.6.1.4.1.2021.4.6.0"
OID_UCD_MEM_BUFFER = "1.3.6.1.4.1.2021.4.14.0"
OID_UCD_MEM_CACHED = "1.3.6.1.4.1.2021.4.15.0"
OID_UCD_DSK_PERCENT = "1.3.6.1.4.1.2021.9.1.9"

# BRIDGE-MIB / Q-BRIDGE-MIB (STP & VLANs)
OID_DOT1D_BASE_BRIDGE_ADDRESS = "1.3.6.1.2.1.17.1.1.0"
OID_DOT1D_STP_PROTOCOL_SPEC = "1.3.6.1.2.1.17.2.1.0"
OID_DOT1Q_VLAN_STATIC_NAME = "1.3.6.1.2.1.17.7.1.4.3.1.1"
OID_DOT1Q_PVID = "1.3.6.1.2.1.17.7.1.4.5.1.1"

# ENTITY-MIB (Firmware, Serial, Model)
OID_ENT_PHY_DESCR = "1.3.6.1.2.1.47.1.1.1.1.2"
OID_ENT_PHY_SW_REV = "1.3.6.1.2.1.47.1.1.1.1.10"
OID_ENT_PHY_SERIAL_NUM = "1.3.6.1.2.1.47.1.1.1.1.11"
OID_ENT_PHY_MODEL_NAME = "1.3.6.1.2.1.47.1.1.1.1.13"

# LLDP-MIB
OID_LLDP_MSG_TX_INTERVAL = "1.0.8802.1.1.2.1.1.1.0"

# ENTITY-SENSOR-MIB (Temperature / Fans)
OID_ENT_PHY_SENSOR_TYPE = "1.3.6.1.2.1.99.1.1.1.1"
OID_ENT_PHY_SENSOR_SCALE = "1.3.6.1.2.1.99.1.1.1.2"
OID_ENT_PHY_SENSOR_PRECISION = "1.3.6.1.2.1.99.1.1.1.3"
OID_ENT_PHY_SENSOR_VALUE = "1.3.6.1.2.1.99.1.1.1.4"

# PoE detection status mapping (RFC 3621)
POE_DETECTION_STATUS = {
    1: "disabled",
    2: "searching",
    3: "delivering_power",
    4: "fault",
    5: "test",
    6: "other_fault",
}

# PoE class to nominal max watts (fallback if per-port mW sensor unavailable)
POE_CLASS_NOMINAL_WATTS = {
    1: 15.4,  # Class 0
    2: 4.0,   # Class 1
    3: 7.0,   # Class 2
    4: 15.4,  # Class 3
    5: 30.0,  # Class 4 (PoE+)
}

POE_PRIORITY_MAP = {
    1: "critical",
    2: "high",
    3: "low",
}

PLATFORMS = ["sensor", "binary_sensor", "switch", "button"]
