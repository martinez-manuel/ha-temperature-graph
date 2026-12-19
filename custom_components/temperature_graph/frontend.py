"""Registro de la tarjeta en el frontend de Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import CoreState, Event, HomeAssistant
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED

from .const import CARD_FILENAME, FRONTEND_URL_BASE, VERSION

_LOGGER = logging.getLogger(__name__)

CARD_URL_PATH = f"{FRONTEND_URL_BASE}/{CARD_FILENAME}"
CARD_URL = f"{CARD_URL_PATH}?v={VERSION}"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Sirve el JS y lo registra como recurso de Lovelace."""
    frontend_dir = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(FRONTEND_URL_BASE, str(frontend_dir), False)]
    )
    # Respaldo: inyecta el módulo en el index (solo afecta a páginas cargadas a partir de ahora).
    add_extra_js_url(hass, CARD_URL)

    if hass.state is CoreState.running:
        await _async_register_lovelace_resource(hass)
    else:

        async def _on_started(_event: Event) -> None:
            await _async_register_lovelace_resource(hass)

        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _on_started)


async def _async_register_lovelace_resource(hass: HomeAssistant) -> None:
    """Crea o actualiza el recurso de Lovelace (solo en modo almacenamiento/UI)."""
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA, MODE_STORAGE

        lovelace = hass.data.get(LOVELACE_DATA)
        if lovelace is None:
            _LOGGER.warning("Lovelace no está cargado; añade el recurso %s a mano", CARD_URL)
            return
        if lovelace.resource_mode != MODE_STORAGE:
            _LOGGER.info(
                "Lovelace en modo YAML: añade el recurso '%s' (type: module) a mano", CARD_URL
            )
            return

        resources = lovelace.resources
        if not resources.loaded:
            await resources.async_load()
            resources.loaded = True

        for item in resources.async_items():
            url = item.get("url", "")
            if url.split("?")[0] == CARD_URL_PATH:
                if url != CARD_URL:
                    await resources.async_update_item(item["id"], {"res_type": "module", "url": CARD_URL})
                    _LOGGER.info("Recurso de Lovelace actualizado a %s", CARD_URL)
                return

        await resources.async_create_item({"res_type": "module", "url": CARD_URL})
        _LOGGER.info("Recurso de Lovelace registrado: %s", CARD_URL)
    except Exception:  # noqa: BLE001 - no debe impedir que arranque la integración
        _LOGGER.exception("No se pudo registrar el recurso de Lovelace %s", CARD_URL)
