"""Temperature Graph: gráficas de temperatura desde MariaDB/MySQL para Lovelace."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_DATABASE, DOMAIN
from .db import DbConfig, TemperatureDb
from .frontend import async_register_frontend
from .websocket import async_register_websocket_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type TemperatureGraphConfigEntry = ConfigEntry[TemperatureDb]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registra la card y los comandos WebSocket una sola vez."""
    await async_register_frontend(hass)
    async_register_websocket_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TemperatureGraphConfigEntry) -> bool:
    """Crea el acceso a la BBDD a partir de la entrada de configuración."""
    entry.runtime_data = TemperatureDb(
        DbConfig(
            host=entry.data[CONF_HOST],
            port=entry.data[CONF_PORT],
            user=entry.data[CONF_USERNAME],
            password=entry.data[CONF_PASSWORD],
            database=entry.data[CONF_DATABASE],
        )
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TemperatureGraphConfigEntry) -> bool:
    """Nada que descargar: las conexiones se abren y cierran por consulta."""
    return True
