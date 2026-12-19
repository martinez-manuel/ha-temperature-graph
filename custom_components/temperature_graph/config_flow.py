"""Config flow: datos de conexión a MariaDB/MySQL."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME

from .const import CONF_DATABASE, DEFAULT_DATABASE, DEFAULT_PORT, DOMAIN
from .db import DatabaseError, DbConfig, TemperatureDb


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
            vol.Required(CONF_PASSWORD): str,
            vol.Required(
                CONF_DATABASE, default=defaults.get(CONF_DATABASE, DEFAULT_DATABASE)
            ): str,
        }
    )


class TemperatureGraphConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pide y valida los datos de conexión."""

    VERSION = 1

    async def _validate(self, data: dict[str, Any]) -> str | None:
        db = TemperatureDb(
            DbConfig(
                host=data[CONF_HOST],
                port=data[CONF_PORT],
                user=data[CONF_USERNAME],
                password=data[CONF_PASSWORD],
                database=data[CONF_DATABASE],
            )
        )
        try:
            await self.hass.async_add_executor_job(db.test_connection)
        except DatabaseError:
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._validate(user_input):
                errors["base"] = error
            else:
                return self.async_create_entry(
                    title=f"{user_input[CONF_DATABASE]}@{user_input[CONF_HOST]}",
                    data=user_input,
                )
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._validate(user_input):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    title=f"{user_input[CONF_DATABASE]}@{user_input[CONF_HOST]}",
                    data=user_input,
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(user_input or dict(entry.data)),
            errors=errors,
        )
