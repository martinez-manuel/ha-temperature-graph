# Temperature Graph para Home Assistant

Integración + tarjeta Lovelace que dibuja la temperatura guardada en una base de datos
**MariaDB/MySQL externa** a Home Assistant, con tres vistas navegables:

| Vista   | Datos                                                         | Navegación                         |
|---------|---------------------------------------------------------------|------------------------------------|
| `day`   | Lecturas de `temperature_readings` del día                    | ◀ ▶, selector de fecha, botón «Hoy» |
| `month` | Un punto por día (máx, mín, media) de `daily_aggregates`      | ◀ ▶, desplegables de mes y año      |
| `year`  | Un punto por mes (media de máx, mín y media) de `daily_aggregates` | ◀ ▶, desplegable de año        |

La tarjeta pide los datos a Home Assistant por su propio WebSocket, así que funciona igual
en local y desde fuera (proxy inverso, Nabu Casa…), sin abrir puertos ni configurar CORS.
Los años de los desplegables se calculan a partir de los datos.

## Esquema esperado

```sql
CREATE TABLE sensors (
  id int NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name varchar(50) NOT NULL,
  location varchar(100) DEFAULT NULL
);
CREATE TABLE temperature_readings (
  id int NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sensor_id int DEFAULT NULL,
  reading_time datetime NOT NULL,      -- hora local
  temperature decimal(5,2) NOT NULL
);
CREATE TABLE daily_aggregates (
  id int NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sensor_id int DEFAULT NULL,
  date date NOT NULL,
  max_temperature decimal(5,2) DEFAULT NULL,
  min_temperature decimal(5,2) DEFAULT NULL,
  avg_temperature decimal(5,2) DEFAULT NULL
);
```

Índices recomendados (aceleran las consultas por rango y evitan días duplicados):

```sql
ALTER TABLE temperature_readings ADD INDEX idx_sensor_time (sensor_id, reading_time);
ALTER TABLE daily_aggregates ADD UNIQUE KEY uq_sensor_date (sensor_id, date);
```

## Instalación

1. **Usuario de solo lectura** en la base de datos:
   ```sql
   CREATE USER '<usuario>'@'%' IDENTIFIED BY '<contraseña>';
   GRANT SELECT ON <base_de_datos>.* TO '<usuario>'@'%';
   ```
2. **HACS** (en versiones recientes aparece como *Marketplace* dentro de *Configuración*)
   → menú ⋮ → *Repositorios personalizados* → URL de este repositorio, tipo **Integración**.
   Instala *Temperature Graph* y reinicia Home Assistant.
3. **Ajustes → Dispositivos y servicios → Añadir integración → Temperature Graph** e introduce
   servidor, puerto, usuario, contraseña y base de datos. Se valida la conexión y que existan las tablas.
   Para cambiar los datos más tarde: menú ⋮ de la integración → *Reconfigurar*.
4. Al arrancar, la integración registra sola el recurso de Lovelace
   `/temperature_graph/temperature-graph-card.js?v=<versión>` (tipo módulo) y lo actualiza en cada versión.
   Recarga el navegador con caché vacía (Ctrl+Shift+R) para que aparezca.
   - Si tus paneles están en **modo YAML**, añade tú el recurso:
     ```yaml
     lovelace:
       resources:
         - url: /temperature_graph/temperature-graph-card.js?v=0.1.2
           type: module
     ```
   - Si ves `Custom element doesn't exist: temperature-graph-card`, comprueba en
     *Ajustes → Paneles → ⋮ → Recursos* que existe el recurso anterior y que la URL abre el JS en el navegador.

## Configuración de la tarjeta

```yaml
type: custom:temperature-graph-card
view: month            # day | month | year (obligatorio)
sensor_id: 1           # id en la tabla sensors
title: Temperaturas mensuales
```

| Opción             | Por defecto            | Descripción |
|--------------------|------------------------|-------------|
| `view`             | —                      | `day`, `month` o `year` |
| `sensor_id`        | `1`                    | Sensor de la tabla `sensors` |
| `title`            | según la vista         | Título; `""` para ocultarlo |
| `series`           | ver abajo              | Series a pintar, nombre y color |
| `unit`             | `°C`                   | Unidad en eje y tooltip |
| `decimals`         | `2`                    | Decimales del tooltip |
| `height`           | `300`                  | Alto de la gráfica en px |
| `y_axis`           | auto                   | `{ min: 15, max: 35 }` |
| `x_axis_name`      | —                      | Rótulo del eje X |
| `y_axis_name`      | —                      | Rótulo del eje Y |
| `smooth`           | `false`                | Línea suavizada |
| `show_symbols`     | `true`                 | Mostrar los puntos |
| `show_legend`      | `true`                 | Mostrar la leyenda |
| `refresh_interval` | `600`                  | Segundos entre refrescos cuando se ve el periodo actual (`0` = nunca) |
| `initial_year` / `initial_month` | actual   | Periodo inicial en vistas mes/año |

Series por defecto:

```yaml
# day
series:
  - key: temperature
    name: Temperatura
    color: "#03a9f4"
# month / year
series:
  - key: max
    name: Temp máxima
    color: orange
  - key: min
    name: Temp mínima
    color: "#2196f3"
  - key: avg
    name: Promedio
    color: green
```

Por ejemplo, solo la media en la vista anual:

```yaml
type: custom:temperature-graph-card
view: year
series:
  - key: avg
    name: Media mensual
    color: green
```

## Desarrollo

```bash
npm install
npm run build   # genera custom_components/temperature_graph/frontend/temperature-graph-card.js
```

El JS compilado se incluye en el repositorio para que HACS lo instale sin pasos extra.

### API WebSocket

| `type`                     | Parámetros                     |
|----------------------------|--------------------------------|
| `temperature_graph/sensors`| —                              |
| `temperature_graph/years`  | `sensor_id`                    |
| `temperature_graph/day`    | `sensor_id`, `date` (YYYY-MM-DD) |
| `temperature_graph/month`  | `sensor_id`, `year`, `month`   |
| `temperature_graph/year`   | `sensor_id`, `year`            |
