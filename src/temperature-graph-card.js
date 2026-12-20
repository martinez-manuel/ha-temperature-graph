import { LitElement, html, css, nothing } from "lit";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent, LegendComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

const CARD_VERSION = "0.2.0";
const DOMAIN = "temperature_graph";

// Valores por defecto de cada magnitud: series, títulos y eje Y.
const METRICS = {
  temperature: {
    unit: "°C",
    decimals: 2,
    series: {
      day: [{ key: "temperature", name: "Temperatura", color: "#03a9f4" }],
      aggregate: [
        { key: "max", name: "Temp máxima", color: "orange" },
        { key: "min", name: "Temp mínima", color: "#2196f3" },
        { key: "avg", name: "Promedio", color: "green" },
      ],
    },
    titles: {
      day: "Temperatura del día",
      month: "Temperaturas mensuales",
      year: "Temperaturas anuales",
    },
  },
  humidity: {
    unit: "%",
    decimals: 1,
    series: {
      day: [{ key: "humidity", name: "Humedad", color: "#26a69a" }],
      aggregate: [
        { key: "max", name: "Hum máxima", color: "#5c6bc0" },
        { key: "min", name: "Hum mínima", color: "#80deea" },
        { key: "avg", name: "Hum media", color: "#26a69a" },
      ],
    },
    titles: {
      day: "Humedad del día",
      month: "Humedad mensual",
      year: "Humedad anual",
    },
  },
};

const pad = (n) => String(n).padStart(2, "0");
const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

class TemperatureGraphCard extends LitElement {
  static properties = {
    hass: { attribute: false },
    _config: { state: true },
    _day: { state: true },
    _year: { state: true },
    _month: { state: true },
    _years: { state: true },
    _data: { state: true },
    _error: { state: true },
    _loading: { state: true },
  };

  static getStubConfig() {
    return { view: "month", sensor_id: 1 };
  }

  setConfig(config) {
    if (!config || !["day", "month", "year"].includes(config.view)) {
      throw new Error("temperature-graph-card: 'view' debe ser day, month o year");
    }
    const view = config.view;
    const metric = config.metric ?? "temperature";
    if (!METRICS[metric]) {
      throw new Error(`temperature-graph-card: 'metric' debe ser ${Object.keys(METRICS).join(" o ")}`);
    }
    const sensorId = config.sensor_id ?? 1;
    const defaults = METRICS[metric];
    const series = (config.series ?? defaults.series[view === "day" ? "day" : "aggregate"]).map((s) => {
      const m = s.metric ?? metric;
      if (!METRICS[m]) throw new Error(`temperature-graph-card: magnitud desconocida en series: ${m}`);
      return { ...s, metric: m, sensor_id: s.sensor_id ?? sensorId };
    });
    this._config = {
      height: 300,
      smooth: false,
      show_legend: true,
      show_symbols: true,
      refresh_interval: 600,
      ...config,
      metric,
      sensor_id: sensorId,
      title: config.title ?? defaults.titles[view],
      series,
    };
    // Una petición por cada (magnitud, sensor) distinto de las series
    this._sources = [...new Map(series.map((s) => [this._sourceKey(s), s])).values()].map((s) => ({
      key: this._sourceKey(s),
      metric: s.metric,
      sensor_id: s.sensor_id,
    }));
    this._years = undefined;
    const now = new Date();
    if (!this._day) {
      this._day = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      this._year = config.initial_year ?? now.getFullYear();
      this._month = config.initial_month ?? now.getMonth() + 1;
    }
    this._data = undefined;
    this._loadedKey = undefined;
  }

  getCardSize() {
    return Math.ceil(((this._config?.height ?? 300) + 100) / 50);
  }

  connectedCallback() {
    super.connectedCallback();
    // HA (masonry, secciones, cambio de vista) desmonta y vuelve a montar las cards:
    // al volver hay que redibujar la gráfica y, si toca, refrescar los datos.
    this.requestUpdate();
    if (this._data && this._isCurrentPeriod()) this._fetch(true);
    clearInterval(this._timer);
    const seconds = Number(this._config?.refresh_interval) || 0;
    if (seconds > 0) {
      this._timer = setInterval(() => {
        if (this._isCurrentPeriod()) this._fetch(true);
      }, seconds * 1000);
    }
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    clearInterval(this._timer);
    this._resizeObserver?.disconnect();
    this._resizeObserver = undefined;
    this._chart?.dispose();
    this._chart = undefined;
  }

  // ---------- datos ----------

  _sourceKey(s) {
    return `${s.metric}:${s.sensor_id}`;
  }

  // Eje Y de una magnitud: valores por defecto, opciones de primer nivel (para
  // la magnitud principal, compatibles con versiones anteriores) y y_axes.<magnitud>
  _axisConfig(metric) {
    const c = this._config;
    const base = { unit: METRICS[metric].unit, decimals: METRICS[metric].decimals };
    const top =
      metric === c.metric
        ? { unit: c.unit, decimals: c.decimals, min: c.y_axis?.min, max: c.y_axis?.max, name: c.y_axis_name }
        : {};
    const extra = c.y_axes?.[metric] ?? {};
    const out = { ...base };
    for (const src of [top, extra]) {
      for (const [k, val] of Object.entries(src)) if (val !== undefined) out[k] = val;
    }
    return out;
  }

  get _lang() {
    return this.hass?.locale?.language || this.hass?.language || "es";
  }

  _periodKey() {
    const v = this._config.view;
    if (v === "day") return `day:${isoDate(this._day)}`;
    if (v === "month") return `month:${this._year}-${this._month}`;
    return `year:${this._year}`;
  }

  _isCurrentPeriod() {
    const now = new Date();
    const v = this._config.view;
    if (v === "day") return isoDate(this._day) === isoDate(now);
    if (v === "month") return this._year === now.getFullYear() && this._month === now.getMonth() + 1;
    return this._year === now.getFullYear();
  }

  async _fetchYears() {
    if (this._years || this._yearsLoading) return;
    this._yearsLoading = true;
    try {
      // Unión de los años de todas las fuentes
      const lists = await Promise.all(
        this._sources.map((src) =>
          this.hass
            .callWS({ type: `${DOMAIN}/years`, sensor_id: src.sensor_id, metric: src.metric })
            .catch(() => [])
        )
      );
      const years = [...new Set(lists.flat())].sort((a, b) => a - b);
      this._years = years.length ? years : [new Date().getFullYear()];
    } finally {
      this._yearsLoading = false;
    }
  }

  async _fetch(force = false) {
    if (!this.hass || !this._config) return;
    const key = this._periodKey();
    if (!force && key === this._loadedKey) return;
    this._loadedKey = key;
    const base = { type: `${DOMAIN}/${this._config.view}` };
    if (this._config.view === "day") base.date = isoDate(this._day);
    else base.year = this._year;
    if (this._config.view === "month") base.month = this._month;

    const token = (this._requestToken = (this._requestToken ?? 0) + 1);
    this._loading = true;
    try {
      const results = await Promise.all(
        this._sources.map((src) => this.hass.callWS({ ...base, sensor_id: src.sensor_id, metric: src.metric }))
      );
      const data = Object.fromEntries(this._sources.map((src, i) => [src.key, results[i]]));
      if (token !== this._requestToken) return;
      this._data = data;
      this._error = undefined;
    } catch (err) {
      if (token !== this._requestToken) return;
      this._error = err?.message || String(err);
      this._data = undefined;
    } finally {
      if (token === this._requestToken) this._loading = false;
    }
  }

  // ---------- navegación ----------

  _shift(step) {
    const v = this._config.view;
    if (v === "day") {
      const d = new Date(this._day);
      d.setDate(d.getDate() + step);
      this._day = d;
    } else if (v === "month") {
      let m = this._month + step;
      let y = this._year;
      if (m < 1) { m = 12; y -= 1; }
      if (m > 12) { m = 1; y += 1; }
      this._month = m;
      this._year = y;
    } else {
      this._year += step;
    }
  }

  _canGoForward() {
    return !this._isCurrentPeriod();
  }

  _canGoBack() {
    if (this._config.view === "day" || !this._years?.length) return true;
    const first = this._years[0];
    if (this._config.view === "year") return this._year > first;
    return this._year > first || this._month > 1;
  }

  _monthName(m, style = "long") {
    const name = new Intl.DateTimeFormat(this._lang, { month: style }).format(new Date(2000, m - 1, 1));
    return name.charAt(0).toUpperCase() + name.slice(1);
  }

  _onDateInput(ev) {
    const [y, m, d] = ev.target.value.split("-").map(Number);
    if (!y || !m || !d) return;
    this._day = new Date(y, m - 1, d);
  }

  _renderNav() {
    const v = this._config.view;
    const today = isoDate(new Date());
    let middle;
    if (v === "day") {
      middle = html`
        <input type="date" .value=${isoDate(this._day)} max=${today} @change=${this._onDateInput} />
        ${this._isCurrentPeriod()
          ? nothing
          : html`<button class="today" @click=${() => {
              const n = new Date();
              this._day = new Date(n.getFullYear(), n.getMonth(), n.getDate());
            }}>Hoy</button>`}
      `;
    } else {
      const years = this._years ?? [this._year];
      const yearSelect = html`
        <select @change=${(e) => (this._year = Number(e.target.value))} aria-label="Año">
          ${years.map((y) => html`<option .value=${String(y)} ?selected=${y === this._year}>${y}</option>`)}
        </select>
      `;
      middle =
        v === "month"
          ? html`
              <select @change=${(e) => (this._month = Number(e.target.value))} aria-label="Mes">
                ${Array.from({ length: 12 }, (_, i) => i + 1).map(
                  (m) => html`<option .value=${String(m)} ?selected=${m === this._month}>${this._monthName(m)}</option>`
                )}
              </select>
              ${yearSelect}
            `
          : yearSelect;
    }
    return html`
      <div class="nav">
        <button class="arrow" ?disabled=${!this._canGoBack()} @click=${() => this._shift(-1)} aria-label="Anterior">&#9664;</button>
        <div class="middle">${middle}</div>
        <button class="arrow" ?disabled=${!this._canGoForward()} @click=${() => this._shift(1)} aria-label="Siguiente">&#9654;</button>
      </div>
    `;
  }

  // ---------- gráfica ----------

  _cssVar(name, fallback) {
    const value = getComputedStyle(this).getPropertyValue(name).trim();
    return value || fallback;
  }

  _chartOption() {
    const c = this._config;
    const v = c.view;
    const pointsOf = (s) => this._data?.[this._sourceKey(s)]?.points ?? [];
    // Puntos de referencia para el eje X de mes/año (todas las fuentes tienen los mismos)
    const points = this._data?.[this._sources[0].key]?.points ?? [];
    const text = this._cssVar("--primary-text-color", "#212121");
    const secondary = this._cssVar("--secondary-text-color", "#727272");
    const divider = this._cssVar("--divider-color", "rgba(0,0,0,.12)");

    // Un eje Y por magnitud: la principal a la izquierda, la otra a la derecha
    const metrics = [...new Set([c.metric, ...c.series.map((s) => s.metric)])].filter((m) =>
      c.series.some((s) => s.metric === m)
    );
    const axes = metrics.map((m) => this._axisConfig(m));
    const fmtFor = (ax) => (val) =>
      val === null || val === undefined || Number.isNaN(val) ? "–" : `${Number(val).toFixed(ax.decimals)} ${ax.unit}`;
    const seriesFmt = c.series.map((s) => fmtFor(axes[metrics.indexOf(s.metric)]));

    const series = c.series.map((s) => {
      const pts = pointsOf(s);
      return {
        name: s.name ?? s.key,
        type: "line",
        yAxisIndex: metrics.indexOf(s.metric),
        smooth: c.smooth,
        showSymbol: c.show_symbols,
        showAllSymbol: true,
        symbolSize: s.symbol_size ?? 6,
        connectNulls: false,
        itemStyle: s.color ? { color: s.color } : undefined,
        lineStyle: { width: s.width ?? 2, type: s.dashed ? "dashed" : "solid" },
        data: v === "day" ? pts.map((p) => [p.x, p[s.key]]) : pts.map((p) => p[s.key]),
      };
    });

    let xAxis;
    if (v === "day") {
      xAxis = {
        type: "value",
        min: 0,
        max: 24,
        interval: 3,
        axisLabel: { color: secondary, hideOverlap: true, formatter: (h) => `${pad(h)}:00` },
      };
    } else {
      const labels = points.map((p) => (v === "year" ? this._monthName(p.x, "short") : p.label));
      xAxis = {
        type: "category",
        data: labels,
        boundaryGap: false,
        axisLabel: { color: secondary, hideOverlap: true },
      };
    }
    xAxis.name = c.x_axis_name;
    xAxis.nameLocation = "middle";
    xAxis.nameGap = 28;
    xAxis.nameTextStyle = { color: secondary };
    xAxis.axisLine = { lineStyle: { color: divider } };
    xAxis.splitLine = { show: v === "day", lineStyle: { color: divider } };

    const yAxis = axes.map((ax, i) => ({
      type: "value",
      position: i === 0 ? "left" : "right",
      scale: true,
      min: ax.min,
      max: ax.max,
      name: ax.name,
      nameTextStyle: { color: secondary },
      axisLabel: { color: secondary, formatter: (val) => `${val} ${ax.unit}` },
      // Solo el eje principal dibuja la rejilla, para no cruzar dos
      splitLine: { show: i === 0, lineStyle: { color: divider } },
    }));
    const hasAxisName = axes.some((ax) => ax.name);

    const hourLabel = (x) => {
      const total = Math.round(x * 60);
      return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
    };
    return {
      animation: false,
      grid: {
        left: 8,
        right: axes.length > 1 ? 8 : 16,
        top: (c.show_legend ? 36 : 12) + (hasAxisName ? 18 : 0), bottom: c.x_axis_name ? 36 : 8, containLabel: true },
      legend: c.show_legend ? { top: 0, textStyle: { color: text } } : { show: false },
      tooltip: {
        trigger: "axis",
        formatter: (params) => {
          if (!params.length) return "";
          const idx = params[0].dataIndex;
          let head;
          if (v === "day") head = hourLabel(params[0].value[0]);
          else if (v === "month") head = `${pad(points[idx].x)} ${this._monthName(this._month)} ${this._year}`;
          else head = `${this._monthName(points[idx].x)} ${this._year}`;
          const rows = params
            .map(
              (p) =>
                `${p.marker} ${p.seriesName}: <b>${seriesFmt[p.seriesIndex](Array.isArray(p.value) ? p.value[1] : p.value)}</b>`
            )
            .join("<br>");
          return `${head}<br>${rows}`;
        },
      },
      xAxis,
      yAxis,
      series,
    };
  }

  _drawChart() {
    const el = this.renderRoot.querySelector(".chart");
    if (!el) return;
    if (this._chart && this._chart.getDom() !== el) {
      this._chart.dispose();
      this._chart = undefined;
    }
    if (!this._chart) {
      this._chart = echarts.init(el);
      this._resizeObserver?.disconnect();
      this._resizeObserver = new ResizeObserver(() => {
        if (!this._chart) return;
        // Si se inicializó sin tamaño (card oculta o aún sin maquetar) se repinta al tenerlo.
        this._chart.resize();
      });
      this._resizeObserver.observe(el);
    }
    this._chart.setOption(this._chartOption(), { notMerge: true });
  }

  // ---------- ciclo de vida ----------

  updated(changed) {
    if (!this.hass || !this._config) return;
    if (this._config.view !== "day") this._fetchYears();
    this._fetch();
    if (changed.has("_data") || changed.has("_config") || !this._chart) this._drawChart();
  }

  render() {
    if (!this._config) return nothing;
    const c = this._config;
    const empty =
      this._data &&
      !c.series.some((s) => (this._data[this._sourceKey(s)]?.points ?? []).some((p) => p[s.key] != null));
    return html`
      <ha-card>
        ${c.title ? html`<div class="header">${c.title}</div>` : nothing}
        ${this._renderNav()}
        <div class="body">
          <div class="chart" style="height:${c.height}px"></div>
          ${this._error ? html`<div class="overlay error">${this._error}</div>` : nothing}
          ${!this._error && empty ? html`<div class="overlay">Sin datos para este periodo</div>` : nothing}
          ${this._loading ? html`<div class="loading"></div>` : nothing}
        </div>
      </ha-card>
    `;
  }

  static styles = css`
    ha-card { padding: 12px 12px 8px; }
    .header { font-size: 1.25em; font-weight: 500; color: var(--primary-text-color); padding: 4px 4px 8px; }
    .nav { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 4px; }
    .middle { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; justify-content: center; }
    button, select, input {
      font: inherit; color: var(--primary-text-color); background: var(--card-background-color, transparent);
      border: 1px solid var(--divider-color); border-radius: 6px; padding: 4px 8px; cursor: pointer;
    }
    input[type="date"] { color-scheme: light dark; }
    button.arrow { min-width: 36px; }
    button:disabled { opacity: 0.35; cursor: default; }
    .body { position: relative; }
    .chart { width: 100%; }
    .overlay {
      position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
      color: var(--secondary-text-color); pointer-events: none; text-align: center; padding: 16px;
    }
    .overlay.error { color: var(--error-color, #db4437); }
    .loading {
      position: absolute; top: 0; left: 0; right: 0; height: 2px;
      background: var(--primary-color); animation: pulse 1s ease-in-out infinite alternate;
    }
    @keyframes pulse { from { opacity: 0.2; } to { opacity: 1; } }
  `;
}

if (!customElements.get("temperature-graph-card")) {
  customElements.define("temperature-graph-card", TemperatureGraphCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "temperature-graph-card",
    name: "Temperature Graph Card",
    description: "Gráfica de temperatura y humedad por día, mes o año desde MariaDB, con navegación.",
    preview: false,
  });
  console.info(`%c TEMPERATURE-GRAPH-CARD %c v${CARD_VERSION} `, "background:#03a9f4;color:#fff", "");
}
