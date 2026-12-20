"""Acceso de solo lectura a la base de datos MariaDB/MySQL."""

from __future__ import annotations

import calendar
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Iterator

import pymysql
import pymysql.cursors


class DatabaseError(Exception):
    """Error al consultar la base de datos."""


@dataclass(frozen=True)
class Metric:
    """Tablas y columna de una magnitud."""

    readings_table: str
    aggregates_table: str
    column: str


# Las columnas de agregados son max_<column>, min_<column> y avg_<column>.
METRICS: dict[str, Metric] = {
    "temperature": Metric("temperature_readings", "daily_aggregates", "temperature"),
    "humidity": Metric("humidity_readings", "daily_humidity_aggregates", "humidity"),
}
DEFAULT_METRIC = "temperature"


def _metric(name: str) -> Metric:
    try:
        return METRICS[name]
    except KeyError as err:
        raise DatabaseError(f"Magnitud desconocida: {name}") from err


@dataclass(frozen=True)
class DbConfig:
    """Parámetros de conexión."""

    host: str
    port: int
    user: str
    password: str
    database: str


def _num(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return round(float(value), 4)
    return round(float(value), 4)


class TemperatureDb:
    """Consultas sobre sensors y las tablas de lecturas y agregados de cada magnitud.

    Todas las funciones son bloqueantes: llamar desde el executor de HA.
    """

    def __init__(self, config: DbConfig) -> None:
        self._config = config

    @contextmanager
    def _cursor(self) -> Iterator[pymysql.cursors.DictCursor]:
        try:
            conn = pymysql.connect(
                host=self._config.host,
                port=self._config.port,
                user=self._config.user,
                password=self._config.password,
                database=self._config.database,
                charset="utf8mb4",
                connect_timeout=5,
                read_timeout=15,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True,
            )
        except pymysql.MySQLError as err:
            raise DatabaseError(f"No se pudo conectar a la base de datos: {err}") from err
        try:
            with conn.cursor() as cursor:
                yield cursor
        except pymysql.MySQLError as err:
            raise DatabaseError(f"Error en la consulta: {err}") from err
        finally:
            conn.close()

    def test_connection(self) -> None:
        """Comprueba la conexión y que existen las tablas de temperatura.

        Las de humedad son opcionales: si faltan, la card lo indica al pedirlas.
        """
        with self._cursor() as cur:
            for table in ("sensors", "temperature_readings", "daily_aggregates"):
                cur.execute(f"SELECT 1 FROM `{table}` LIMIT 1")
                cur.fetchall()

    def sensors(self) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            cur.execute("SELECT id, name, location FROM sensors ORDER BY id")
            return [dict(row) for row in cur.fetchall()]

    def years(self, sensor_id: int, metric: str = DEFAULT_METRIC) -> list[int]:
        """Años con datos, en orden ascendente."""
        mt = _metric(metric)
        with self._cursor() as cur:
            cur.execute(
                "SELECT MIN(reading_time) AS first, MAX(reading_time) AS last "
                f"FROM `{mt.readings_table}` WHERE sensor_id = %s",
                (sensor_id,),
            )
            r = cur.fetchone() or {}
            cur.execute(
                "SELECT MIN(`date`) AS first, MAX(`date`) AS last "
                f"FROM `{mt.aggregates_table}` WHERE sensor_id = %s",
                (sensor_id,),
            )
            a = cur.fetchone() or {}
        bounds = [v for v in (r.get("first"), r.get("last"), a.get("first"), a.get("last")) if v]
        if not bounds:
            return [date.today().year]
        first = min(v.year for v in bounds)
        last = max(max(v.year for v in bounds), date.today().year)
        return list(range(first, last + 1))

    def day(self, sensor_id: int, day: date, metric: str = DEFAULT_METRIC) -> dict[str, Any]:
        """Lecturas de un día. x = hora decimal (0-24) en hora local de la BBDD.

        El valor va en la clave con el nombre de la magnitud (temperature, humidity).
        """
        mt = _metric(metric)
        start = datetime.combine(day, datetime.min.time())
        end = start + timedelta(days=1)
        with self._cursor() as cur:
            cur.execute(
                f"SELECT reading_time, `{mt.column}` AS value FROM `{mt.readings_table}` "
                "WHERE sensor_id = %s AND reading_time >= %s AND reading_time < %s "
                "ORDER BY reading_time",
                (sensor_id, start, end),
            )
            rows = cur.fetchall()
        points = [
            {
                "x": row["reading_time"].hour
                + row["reading_time"].minute / 60
                + row["reading_time"].second / 3600,
                "label": row["reading_time"].strftime("%H:%M"),
                metric: _num(row["value"]),
            }
            for row in rows
        ]
        return {"view": "day", "metric": metric, "date": day.isoformat(), "points": points}

    def month(
        self, sensor_id: int, year: int, month: int, metric: str = DEFAULT_METRIC
    ) -> dict[str, Any]:
        """Un punto por día del mes (null si no hay datos)."""
        mt = _metric(metric)
        c = mt.column
        days_in_month = calendar.monthrange(year, month)[1]
        start = date(year, month, 1)
        end = start + timedelta(days=days_in_month)
        with self._cursor() as cur:
            # GROUP BY protege frente a filas duplicadas en daily_aggregates
            cur.execute(
                f"SELECT `date` AS d, MAX(`max_{c}`) AS max_t, "
                f"MIN(`min_{c}`) AS min_t, AVG(`avg_{c}`) AS avg_t "
                f"FROM `{mt.aggregates_table}` WHERE sensor_id = %s AND `date` >= %s AND `date` < %s "
                "GROUP BY `date` ORDER BY `date`",
                (sensor_id, start, end),
            )
            by_day = {row["d"].day: row for row in cur.fetchall()}
        points = []
        for d in range(1, days_in_month + 1):
            row = by_day.get(d, {})
            points.append(
                {
                    "x": d,
                    "label": f"{d:02d}",
                    "max": _num(row.get("max_t")),
                    "min": _num(row.get("min_t")),
                    "avg": _num(row.get("avg_t")),
                }
            )
        return {"view": "month", "metric": metric, "year": year, "month": month, "points": points}

    def year(self, sensor_id: int, year: int, metric: str = DEFAULT_METRIC) -> dict[str, Any]:
        """Un punto por mes: media de máximas, de mínimas y de medias diarias."""
        mt = _metric(metric)
        c = mt.column
        start = date(year, 1, 1)
        end = date(year + 1, 1, 1)
        with self._cursor() as cur:
            cur.execute(
                f"SELECT MONTH(`date`) AS m, AVG(`max_{c}`) AS max_t, "
                f"AVG(`min_{c}`) AS min_t, AVG(`avg_{c}`) AS avg_t "
                f"FROM `{mt.aggregates_table}` WHERE sensor_id = %s AND `date` >= %s AND `date` < %s "
                "GROUP BY MONTH(`date`) ORDER BY m",
                (sensor_id, start, end),
            )
            by_month = {int(row["m"]): row for row in cur.fetchall()}
        points = []
        for m in range(1, 13):
            row = by_month.get(m, {})
            points.append(
                {
                    "x": m,
                    "label": f"{m:02d}",
                    "max": _num(row.get("max_t")),
                    "min": _num(row.get("min_t")),
                    "avg": _num(row.get("avg_t")),
                }
            )
        return {"view": "year", "metric": metric, "year": year, "points": points}
