/**
 * Tailg Control Card — remote-control panel for the TAILG Smart integration.
 *
 * Auto-discovers the integration's button / binary_sensor / sensor entities
 * from the entity registry (platform === "tailg"), so no entity IDs need to
 * be configured. Optionally pin one vehicle with `device_id`.
 *
 * YAML:
 *   type: custom:tailg-control-card
 *   title: 台铃远程控制
 */
const BUTTON_ORDER = ["lock", "unlock", "start", "stop", "find_vehicle", "open_cushion"];
const BUTTON_LABELS = {
  lock: "远程锁车",
  unlock: "远程解锁",
  start: "远程启动",
  stop: "远程停止",
  find_vehicle: "寻车",
  open_cushion: "打开座桶",
};
const STATUS_KEYS = ["power", "defence", "online", "battery", "voltage", "gps_report_time"];

class TailgControlCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._busy = null;
    this._note = null;
    this._timer = null;
    this._boundClick = this._onClick.bind(this);
  }

  static getStubConfig() {
    return { title: "台铃远程控制" };
  }

  setConfig(config) {
    this._config = config || {};
    if (!this.shadowRoot.getElementById("root")) {
      this.shadowRoot.innerHTML = `<style>${TailgControlCard.styles}</style><div id="root"></div>`;
      this.shadowRoot.getElementById("root").addEventListener("click", this._boundClick);
    }
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 5;
  }

  disconnectedCallback() {
    if (this._timer) clearTimeout(this._timer);
  }

  _discover() {
    const hass = this._hass;
    const result = { buttons: [], status: {} };
    if (!hass) return result;
    const deviceId = this._config && this._config.device_id;
    const reg = hass.entities || {};

    // Primary path: entity registry knows platform + translation_key.
    for (const [id, entry] of Object.entries(reg)) {
      if (!entry || entry.platform !== "tailg") continue;
      if (deviceId && entry.device_id !== deviceId) continue;
      const key = entry.translation_key || "";
      if (id.startsWith("button.") && BUTTON_ORDER.includes(key)) {
        result.buttons.push({ id, key });
      } else if (STATUS_KEYS.includes(key) && !result.status[key]) {
        result.status[key] = id;
      }
    }
    if (result.buttons.length || Object.keys(result.status).length) {
      result.buttons.sort((a, b) => BUTTON_ORDER.indexOf(a.key) - BUTTON_ORDER.indexOf(b.key));
      return result;
    }

    // Fallback: match states by Chinese friendly-name suffix.
    const states = hass.states || {};
    const nameToKey = Object.entries(BUTTON_LABELS);
    for (const [id, st] of Object.entries(states)) {
      const name = String((st.attributes && st.attributes.friendly_name) || "");
      const short = name.split(" ").pop();
      if (id.startsWith("button.")) {
        const hit = nameToKey.find(([, label]) => short === label || label.endsWith(short) || short.endsWith(label));
        if (hit) result.buttons.push({ id, key: hit[0] });
      } else if (id.startsWith("binary_sensor.")) {
        if (name.includes("通电状态")) result.status.power = id;
        else if (name.includes("防盗设防")) result.status.defence = id;
        else if (name.includes("车辆在线")) result.status.online = id;
      } else if (id.startsWith("sensor.")) {
        if (!result.status.battery && name.includes("电量")) result.status.battery = id;
        else if (!result.status.voltage && name.includes("电池电压")) result.status.voltage = id;
        else if (!result.status["gps_report_time"] && name.includes("GPS 上报时间")) result.status["gps_report_time"] = id;
      }
    }
    const dedup = new Map();
    for (const b of result.buttons) if (!dedup.has(b.key)) dedup.set(b.key, b);
    result.buttons = BUTTON_ORDER.map((k) => dedup.get(k)).filter(Boolean);
    return result;
  }

  _fmtClock(iso) {
    if (!iso || iso === "unknown" || iso === "unavailable") return "—";
    const d = new Date(iso);
    if (isNaN(d)) return String(iso);
    const now = new Date();
    const hm = d.toLocaleTimeString("zh-CN", { hour12: false });
    if (d.toDateString() === now.toDateString()) return hm;
    return `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
  }

  _timeAgo(iso) {
    if (!iso) return "";
    const sec = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
    if (isNaN(sec) || sec < 0) return "";
    if (sec < 60) return `${sec} 秒前`;
    if (sec < 3600) return `${Math.floor(sec / 60)} 分钟前`;
    return `${Math.floor(sec / 3600)} 小时前`;
  }

  _render() {
    const root = this.shadowRoot.getElementById("root");
    if (!root || !this._hass) return;
    const states = this._hass.states || {};
    const { buttons, status } = this._discover();
    const stateOf = (key) => (status[key] ? states[status[key]] : null);
    const power = stateOf("power");
    const defence = stateOf("defence");
    const online = stateOf("online");
    const battery = stateOf("battery");
    const voltage = stateOf("voltage");
    const gps = stateOf("gps_report_time");

    const chips = [];
    if (power) {
      const on = power.state === "on";
      chips.push({
        k: "通电状态 (acc)",
        v: on ? "已通电" : power.state === "off" ? "未通电" : "未知",
        cls: on ? "good" : "muted",
      });
    }
    if (defence) {
      const on = defence.state === "on";
      chips.push({
        k: "防盗设防",
        v: on ? "已设防 / 已锁" : defence.state === "off" ? "已解锁" : "未知",
        cls: on ? "warn" : "good",
      });
    }
    if (online) {
      const on = online.state === "on";
      chips.push({
        k: "车辆在线（推断）",
        v: on ? "在线" : online.state === "off" ? "离线" : "未知",
        cls: on ? "good" : "muted",
      });
    }
    if (battery) {
      const unit = (battery.attributes && battery.attributes.unit_of_measurement) || "%";
      chips.push({ k: "电量", v: `${battery.state}${unit}`, cls: "" });
    }
    if (voltage) {
      const unit = (voltage.attributes && voltage.attributes.unit_of_measurement) || "V";
      chips.push({ k: "电池电压", v: `${voltage.state}${unit}`, cls: "" });
    }
    if (gps) {
      chips.push({
        k: "GPS 上报",
        v: this._fmtClock(gps.state),
        sub: this._timeAgo(gps.last_reported || gps.last_updated),
        cls: "",
      });
    }

    const title = (this._config && this._config.title) || "台铃远程控制";
    const noteHtml = this._note
      ? `<div class="note ${this._note.ok ? "ok" : "err"}">${this._note.text}</div>`
      : "";

    const buttonsHtml = buttons.length
      ? buttons
          .map((b) => {
            const st = states[b.id];
            const label =
              (st && st.attributes && st.attributes.friendly_name
                ? String(st.attributes.friendly_name).split(" ").pop()
                : "") || BUTTON_LABELS[b.key] || b.key;
            const busy = this._busy === b.id;
            return `<button data-entity="${b.id}" class="act ${b.key}${busy ? " busy" : ""}" ${
              this._busy ? "disabled" : ""
            }>${busy ? "发送中…" : label}</button>`;
          })
          .join("")
      : `<div class="empty">未找到台铃按钮实体。请确认 TAILG Smart 集成已加载，或在卡片配置里指定 device_id。</div>`;

    root.innerHTML = `
      <ha-card>
        <div class="head">
          <div class="title">${title}</div>
          ${noteHtml}
        </div>
        <div class="chips">${chips
          .map(
            (c) =>
              `<div class="chip"><div class="k">${c.k}</div><div class="v ${c.cls || ""}">${c.v}${
                c.sub ? `<small>${c.sub}</small>` : ""
              }</div></div>`
          )
          .join("")}</div>
        <div class="btns">${buttonsHtml}</div>
      </ha-card>
    `;
  }

  async _onClick(ev) {
    const btn = ev.target && ev.target.closest ? ev.target.closest("button[data-entity]") : null;
    if (!btn || this._busy || !this._hass) return;
    const entityId = btn.getAttribute("data-entity");
    const label = btn.textContent.trim();
    this._busy = entityId;
    this._note = { ok: true, text: `${label} 发送中…` };
    this._render();
    try {
      await this._hass.callService("button", "press", { entity_id: entityId });
      this._note = { ok: true, text: `${label} 已下发` };
    } catch (err) {
      const msg = (err && (err.message || err.error || err)) || "未知错误";
      this._note = { ok: false, text: `${label} 失败：${String(msg).slice(0, 180)}` };
    } finally {
      this._busy = null;
      this._render();
      if (this._timer) clearTimeout(this._timer);
      this._timer = setTimeout(() => {
        this._note = null;
        this._render();
      }, 6000);
    }
  }

  static styles = `
    :host { display: block; }
    ha-card {
      background: var(--ha-card-background, var(--card-background-color, #fff));
      color: var(--primary-text-color, #1a1a1a);
      border-radius: var(--ha-card-border-radius, 12px);
      border: 1px solid var(--divider-color, rgba(127,127,127,.25));
      box-shadow: var(--ha-card-box-shadow, none);
      padding: 16px;
      font-family: var(--paper-font-body1_-_font-family, inherit);
    }
    .head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
    .title { font-size: 16px; font-weight: 600; }
    .note { font-size: 12.5px; padding: 4px 10px; border-radius: 999px; }
    .note.ok { background: rgba(46,160,67,.15); color: var(--success-color, #2e7d32); }
    .note.err { background: rgba(217,83,79,.15); color: var(--error-color, #c62828); }
    .chips { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 8px; margin-bottom: 14px; }
    .chip { background: var(--secondary-background-color, rgba(127,127,127,.08)); border-radius: 10px; padding: 8px 10px; }
    .chip .k { font-size: 11px; color: var(--secondary-text-color, #6b7280); margin-bottom: 2px; }
    .chip .v { font-size: 14px; font-weight: 600; }
    .chip .v small { display: block; font-size: 10.5px; font-weight: 400; color: var(--secondary-text-color, #6b7280); }
    .good { color: var(--success-color, #2e7d32); }
    .warn { color: var(--warning-color, #ed6c02); }
    .muted { color: var(--secondary-text-color, #6b7280); }
    .btns { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
    button.act {
      padding: 12px 10px; font-size: 14px; font-weight: 600; cursor: pointer;
      border-radius: 10px; color: var(--primary-text-color, #1a1a1a);
      border: 1px solid var(--divider-color, rgba(127,127,127,.35));
      background: var(--secondary-background-color, rgba(127,127,127,.08));
      transition: transform .06s ease, filter .15s ease;
    }
    button.act:hover { filter: brightness(0.96); }
    button.act:active { transform: scale(.98); }
    button.act:disabled { opacity: .45; cursor: not-allowed; }
    button.lock { border-color: var(--warning-color, #ed6c02); }
    button.unlock { border-color: var(--success-color, #2e7d32); }
    button.start { border-color: var(--primary-color, #03a9f4); }
    button.stop { border-color: var(--error-color, #c62828); }
    .empty { font-size: 12.5px; color: var(--secondary-text-color, #6b7280); grid-column: 1 / -1; }
  `;
}

if (!customElements.get("tailg-control-card")) {
  customElements.define("tailg-control-card", TailgControlCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "tailg-control-card",
    name: "台铃远程控制",
    description: "台铃电动车状态与远程控制按钮（自动发现实体）",
    preview: true,
  });
}
