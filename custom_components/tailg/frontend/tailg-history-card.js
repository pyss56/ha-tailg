class TailgHistoryCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  setConfig(config) {
    if (!config.entity) {
      throw new Error("请配置 entity，例如 sensor.tailg_smart_this_months_riding_distance");
    }
    this.config = config;
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 5;
  }

  _render() {
    if (!this.config || !this._hass) return;
    const state = this._hass.states[this.config.entity];
    const card = document.createElement("ha-card");
    const style = document.createElement("style");
    style.textContent = `
      .wrap { padding: 16px; }
      h2 { margin: 0; font-size: 20px; }
      .total { margin: 6px 0 18px; color: var(--secondary-text-color); }
      .chart { height: 166px; display: flex; align-items: end; gap: 7px;
               border-bottom: 1px solid var(--divider-color); padding: 0 4px 3px; }
      .column { flex: 1; min-width: 12px; height: 100%; display: flex;
                flex-direction: column; justify-content: end; align-items: center; gap: 5px; }
      .bar { width: min(100%, 26px); min-height: 3px; border-radius: 5px 5px 1px 1px;
             background: var(--primary-color); cursor: default; }
      .label { font-size: 10px; color: var(--secondary-text-color); white-space: nowrap; }
      .empty { color: var(--secondary-text-color); padding: 18px 0; }
      .days { margin-top: 16px; display: grid; gap: 8px; }
      .day { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }
      .muted { color: var(--secondary-text-color); }
    `;
    card.append(style);
    const wrap = document.createElement("div");
    wrap.className = "wrap";
    card.append(wrap);

    if (!state) {
      const message = document.createElement("div");
      message.className = "empty";
      message.textContent = `找不到实体：${this.config.entity}`;
      wrap.append(message);
      this.shadowRoot.replaceChildren(card);
      return;
    }

    const history = Array.isArray(state.attributes.daily_history)
      ? [...state.attributes.daily_history].filter((item) => Number(item.distance_km) > 0)
      : [];
    history.sort((a, b) => String(a.date).localeCompare(String(b.date)));

    const title = document.createElement("h2");
    title.textContent = this.config.title || "骑行历史";
    wrap.append(title);
    const total = document.createElement("div");
    total.className = "total";
    total.textContent = `本月累计 ${Number(state.state || 0).toFixed(2)} km · ${state.attributes.total_duration || "暂无时长"}`;
    wrap.append(total);

    if (!history.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = "本月暂无有效骑行记录";
      wrap.append(empty);
      this.shadowRoot.replaceChildren(card);
      return;
    }

    const visible = history.slice(-this.config.days || -14);
    const maximum = Math.max(...visible.map((item) => Number(item.distance_km) || 0), 1);
    const chart = document.createElement("div");
    chart.className = "chart";
    visible.forEach((item) => {
      const column = document.createElement("div");
      column.className = "column";
      const bar = document.createElement("div");
      bar.className = "bar";
      bar.style.height = `${Math.max(4, (Number(item.distance_km) / maximum) * 100)}%`;
      bar.title = `${item.date}: ${Number(item.distance_km).toFixed(2)} km，${item.duration || ""}`;
      const label = document.createElement("div");
      label.className = "label";
      label.textContent = String(item.date || "").slice(5).replace("-", "/");
      column.append(bar, label);
      chart.append(column);
    });
    wrap.append(chart);

    const days = document.createElement("div");
    days.className = "days";
    [...history].reverse().slice(0, 5).forEach((item) => {
      const row = document.createElement("div");
      row.className = "day";
      const date = document.createElement("span");
      date.textContent = item.date || "未知日期";
      const detail = document.createElement("span");
      detail.className = "muted";
      detail.textContent = `${Number(item.distance_km).toFixed(2)} km · ${item.duration || ""} · ${item.trip_count || 0} 次`;
      row.append(date, detail);
      days.append(row);
    });
    wrap.append(days);
    this.shadowRoot.replaceChildren(card);
  }
}

customElements.define("tailg-history-card", TailgHistoryCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "tailg-history-card",
  name: "TAILG 骑行历史",
  description: "显示台铃本月每日骑行里程图表",
});
