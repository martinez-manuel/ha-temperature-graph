"""Temperature Graph: gráficas de temperatura desde MariaDB/MySQL para Lovelace."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CARD_FILENAME, CONF_DATABASE, DOMAIN, FRONTEND_URL_BASE, VERSION
from .db import DbConfig, TemperatureDb
from .websocket import async_register_websocket_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type TemperatureGraphConfigEntry = ConfigEntry[TemperatureDb]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Registra la card y los comandos WebSocket una sola vez."""
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL_BASE, str(frontend_dir), False)]
    )
    add_extra_js_url(hass, f"{FRONTEND_URL_BASE}/{CARD_FILENAME}?v={VERSION}")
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
