"""Config flow and options flow for Araknis Networks Switch."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .clients import AraknisClientError, AraknisConnectionError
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
    KNOWN_MODELS,
    PROTOCOL_SNMP,
    PROTOCOL_SNMP_SSH,
    PROTOCOL_SNMP_TELNET,
    PROTOCOL_SSH,
    PROTOCOL_TELNET,
    PROTOCOLS,
    SNMP_AUTH_NONE,
    SNMP_AUTH_PROTOCOLS,
    SNMP_PRIV_NONE,
    SNMP_PRIV_PROTOCOLS,
    SNMP_V2C,
    SNMP_V3,
    SNMP_VERSIONS,
)
from .coordinator import build_client

_LOGGER = logging.getLogger(__name__)


class AraknisSwitchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a multi-step config flow for Araknis Networks Switches."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._pending_errors: dict[str, str] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: Switch name, host/IP, model, and protocol selection."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            user_input[CONF_HOST] = host
            self._data.update(user_input)

            protocol = user_input[CONF_PROTOCOL]
            if protocol in (PROTOCOL_SNMP, PROTOCOL_SNMP_SSH, PROTOCOL_SNMP_TELNET):
                return await self.async_step_snmp()
            return await self.async_step_cli()

        model_options = list(KNOWN_MODELS.keys())
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="Araknis Switch"): str,
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_MODEL, default=DEFAULT_MODEL): SelectSelector(
                    SelectSelectorConfig(
                        options=model_options,
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Required(CONF_PROTOCOL, default=PROTOCOL_SNMP_SSH): SelectSelector(
                    SelectSelectorConfig(
                        options=PROTOCOLS,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="protocol",
                    )
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_snmp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2: SNMP configuration."""
        errors: dict[str, str] = self._pending_errors.copy()
        self._pending_errors.clear()

        if user_input is not None:
            self._data.update(user_input)
            if user_input.get(CONF_SNMP_VERSION) == SNMP_V3:
                return await self.async_step_snmp_v3()

            protocol = self._data[CONF_PROTOCOL]
            if protocol in (PROTOCOL_SNMP_SSH, PROTOCOL_SNMP_TELNET):
                return await self.async_step_cli()
            return await self._async_validate_and_create(errors, "snmp")

        schema = vol.Schema(
            {
                vol.Required(CONF_SNMP_PORT, default=DEFAULT_SNMP_PORT): int,
                vol.Required(CONF_SNMP_VERSION, default=SNMP_V2C): SelectSelector(
                    SelectSelectorConfig(
                        options=SNMP_VERSIONS,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_SNMP_READ_COMMUNITY, default=DEFAULT_SNMP_READ_COMMUNITY
                ): str,
                vol.Optional(
                    CONF_SNMP_WRITE_COMMUNITY, default=DEFAULT_SNMP_WRITE_COMMUNITY
                ): str,
            }
        )
        return self.async_show_form(step_id="snmp", data_schema=schema, errors=errors)

    async def async_step_snmp_v3(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2b: SNMPv3 USM credentials."""
        errors: dict[str, str] = self._pending_errors.copy()
        self._pending_errors.clear()

        if user_input is not None:
            self._data.update(user_input)
            protocol = self._data[CONF_PROTOCOL]
            if protocol in (PROTOCOL_SNMP_SSH, PROTOCOL_SNMP_TELNET):
                return await self.async_step_cli()
            return await self._async_validate_and_create(errors, "snmp_v3")

        schema = vol.Schema(
            {
                vol.Required(CONF_SNMP_V3_USER): str,
                vol.Required(
                    CONF_SNMP_V3_AUTH_PROTOCOL, default=SNMP_AUTH_NONE
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=SNMP_AUTH_PROTOCOLS,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_SNMP_V3_AUTH_KEY, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(
                    CONF_SNMP_V3_PRIV_PROTOCOL, default=SNMP_PRIV_NONE
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=SNMP_PRIV_PROTOCOLS,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_SNMP_V3_PRIV_KEY, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(
            step_id="snmp_v3", data_schema=schema, errors=errors
        )

    async def async_step_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 3: SSH or Telnet credentials."""
        errors: dict[str, str] = self._pending_errors.copy()
        self._pending_errors.clear()
        protocol = self._data.get(CONF_PROTOCOL, PROTOCOL_SSH)
        default_port = (
            DEFAULT_TELNET_PORT
            if protocol in (PROTOCOL_TELNET, PROTOCOL_SNMP_TELNET)
            else DEFAULT_SSH_PORT
        )

        if user_input is not None:
            self._data.update(user_input)
            return await self._async_validate_and_create(errors, "cli")

        schema = vol.Schema(
            {
                vol.Required(CONF_CLI_PORT, default=default_port): int,
                vol.Required(CONF_CLI_USERNAME, default="araknis"): str,
                vol.Required(CONF_CLI_PASSWORD, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Optional(CONF_CLI_ENABLE_PASSWORD, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(step_id="cli", data_schema=schema, errors=errors)

    async def _async_validate_and_create(
        self, errors: dict[str, str], step_id: str
    ) -> FlowResult:
        """Test connectivity to the switch and create the config entry."""
        client = build_client(self._data)
        try:
            info = await client.async_test_connection()
        except AraknisConnectionError as err:
            _LOGGER.warning("Cannot connect to Araknis switch: %s", err)
            errors["base"] = "cannot_connect"
        except AraknisClientError as err:
            _LOGGER.warning("Client error validating Araknis switch: %s", err)
            errors["base"] = "invalid_auth"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error validating Araknis switch")
            errors["base"] = "unknown"
        finally:
            await client.async_close()

        if errors:
            self._pending_errors = errors
            if step_id == "snmp":
                return await self.async_step_snmp()
            if step_id == "snmp_v3":
                return await self.async_step_snmp_v3()
            return await self.async_step_cli()

        unique_id = (
            info.get("mac") or f"{self._data[CONF_HOST]}:{self._data.get(CONF_SNMP_PORT, DEFAULT_SNMP_PORT)}"
        ).lower()
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        if info.get("model"):
            self._data[CONF_MODEL] = info["model"]

        title = self._data.get(CONF_NAME) or info.get("hostname") or self._data[CONF_HOST]
        return self.async_create_entry(title=title, data=self._data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return AraknisSwitchOptionsFlow(config_entry)


class AraknisSwitchOptionsFlow(OptionsFlow):
    """Handle options updates for an existing Araknis switch."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage polling interval, PoE cycle delay, and port count override."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = {**self._config_entry.data, **self._config_entry.options}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_POLL_INTERVAL,
                    default=int(current.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5, max=300, step=5, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_POE_CYCLE_DELAY,
                    default=int(
                        current.get(CONF_POE_CYCLE_DELAY, DEFAULT_POE_CYCLE_DELAY)
                    ),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=60, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_PORT_COUNT,
                    default=int(current.get(CONF_PORT_COUNT, DEFAULT_PORT_COUNT)),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=52, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
