"""Comandos WebSocket que consume la card."""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .db import DEFAULT_METRIC, METRICS, DatabaseError, TemperatureDb

METRIC_SCHEMA = {vol.Optional("metric", default=DEFAULT_METRIC): vol.In(list(METRICS))}


def _get_db(hass: HomeAssistant) -> TemperatureDb | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    return None


async def _run(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    func: Callable[[TemperatureDb], Any],
) -> None:
    db = _get_db(hass)
    if db is None:
        connection.send_error(msg["id"], "not_configured", "Temperature Graph no está configurada")
        return
    try:
        result = await hass.async_add_executor_job(func, db)
    except DatabaseError as err:
        connection.send_error(msg["id"], "database_error", str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sensors"})
@websocket_api.async_response
async def ws_sensors(hass, connection, msg) -> None:
    await _run(hass, connection, msg, lambda db: db.sensors())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/years",
        vol.Required("sensor_id"): vol.Coerce(int),
        **METRIC_SCHEMA,
    }
)
@websocket_api.async_response
async def ws_years(hass, connection, msg) -> None:
    await _run(hass, connection, msg, lambda db: db.years(msg["sensor_id"], msg["metric"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/day",
        vol.Required("sensor_id"): vol.Coerce(int),
        **METRIC_SCHEMA,
        vol.Required("date"): vol.All(str, vol.Coerce(date.fromisoformat)),
    }
)
@websocket_api.async_response
async def ws_day(hass, connection, msg) -> None:
    await _run(hass, connection, msg, lambda db: db.day(msg["sensor_id"], msg["date"], msg["metric"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/month",
        vol.Required("sensor_id"): vol.Coerce(int),
        **METRIC_SCHEMA,
        vol.Required("year"): vol.All(vol.Coerce(int), vol.Range(min=1970, max=2200)),
        vol.Required("month"): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
    }
)
@websocket_api.async_response
async def ws_month(hass, connection, msg) -> None:
    await _run(
        hass, connection, msg, lambda db: db.month(msg["sensor_id"], msg["year"], msg["month"], msg["metric"])
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/year",
        vol.Required("sensor_id"): vol.Coerce(int),
        **METRIC_SCHEMA,
        vol.Required("year"): vol.All(vol.Coerce(int), vol.Range(min=1970, max=2200)),
    }
)
@websocket_api.async_response
async def ws_year(hass, connection, msg) -> None:
    await _run(hass, connection, msg, lambda db: db.year(msg["sensor_id"], msg["year"], msg["metric"]))


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    for handler in (ws_sensors, ws_years, ws_day, ws_month, ws_year):
        websocket_api.async_register_command(hass, handler)
