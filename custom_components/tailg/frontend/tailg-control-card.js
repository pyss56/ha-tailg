/**
 * Tailg Control Card — vehicle overview + remote-control panel for the
 * TAILG Smart integration (v2, inspired by the TAILG app / wongz card layout).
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
  lock: "锁车",
  unlock: "解锁",
  start: "启动",
  stop: "停止",
  find_vehicle: "寻车",
  open_cushion: "座桶",
};
const BUTTON_ICONS = {
  lock: "mdi:lock",
  unlock: "mdi:lock-open-variant",
  start: "mdi:power",
  stop: "mdi:power-off",
  find_vehicle: "mdi:map-marker-radius",
  open_cushion: "mdi:seat",
};
const DEFAULT_MAP_URL = "/map/map";
const GEOCODE_TTL_MS = 30 * 60 * 1000;
const GEOCACHE_PREFIX = "tailg-control-card:geocode:";
const LOC_REFRESH_MIN_MS = 120 * 1000;

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// WGS-84 → GCJ-02（与 amap-map-card 对 device_tracker 坐标的处理保持一致）
function wgs84ToGcj02(lat, lon) {
  const a = 6378245.0;
  const ee = 0.00669342162296594323;
  if (lon < 72.004 || lon > 137.8347 || lat < 0.8293 || lat > 55.8271) return [lat, lon];
  const tLat = lat - 35.0;
  const tLon = lon - 105.0;
  const dLat = (() => {
    let r = -100.0 + 2.0 * tLon + 3.0 * tLat + 0.2 * tLat * tLat + 0.1 * tLon * tLat + 0.2 * Math.sqrt(Math.abs(tLon));
    r += ((20.0 * Math.sin(6.0 * tLon * Math.PI) + 20.0 * Math.sin(2.0 * tLon * Math.PI)) * 2.0) / 3.0;
    r += ((20.0 * Math.sin(tLat * Math.PI) + 40.0 * Math.sin((tLat / 3.0) * Math.PI)) * 2.0) / 3.0;
    r += ((160.0 * Math.sin((tLat / 12.0) * Math.PI) + 320 * Math.sin((tLat * Math.PI) / 30.0)) * 2.0) / 3.0;
    return r;
  })();
  const dLon = (() => {
    let r = 300.0 + tLon + 2.0 * tLat + 0.1 * tLon * tLon + 0.1 * tLon * tLat + 0.1 * Math.sqrt(Math.abs(tLon));
    r += ((20.0 * Math.sin(6.0 * tLon * Math.PI) + 20.0 * Math.sin(2.0 * tLon * Math.PI)) * 2.0) / 3.0;
    r += ((20.0 * Math.sin(tLon * Math.PI) + 40.0 * Math.sin((tLon / 3.0) * Math.PI)) * 2.0) / 3.0;
    r += ((150.0 * Math.sin((tLon / 12.0) * Math.PI) + 300.0 * Math.sin((tLon / 30.0) * Math.PI)) * 2.0) / 3.0;
    return r;
  })();
  const radLat = (lat / 180.0) * Math.PI;
  let magic = Math.sin(radLat);
  magic = 1 - ee * magic * magic;
  const sqrtMagic = Math.sqrt(magic);
  const mgLat = lat + (dLat * 180.0) / (((a * (1 - ee)) / (magic * sqrtMagic)) * Math.PI);
  const mgLon = lon + (dLon * 180.0) / ((a / sqrtMagic) * Math.cos(radLat) * Math.PI);
  return [mgLat, mgLon];
}

const STATUS_KEYS = [
  "power",
  "defence",
  "online",
  "battery",
  "voltage",
  "range",
  "monthly_trip_mileage",
  "latest_trip_mileage",
  "latest_trip_duration",
  "gps_report_time",
];
const METRIC_KEYS = [
  ["range", "预计续航", "km"],
  ["voltage", "电池电压", "V"],
  ["monthly_trip_mileage", "本月骑行", "km"],
  ["latest_trip_mileage", "最近行程", "km"],
];

function batteryIcon(pct) {
  if (pct == null || isNaN(pct)) return "mdi:battery-unknown";
  if (pct >= 95) return "mdi:battery";
  if (pct >= 85) return "mdi:battery-90";
  if (pct >= 75) return "mdi:battery-80";
  if (pct >= 65) return "mdi:battery-70";
  if (pct >= 55) return "mdi:battery-60";
  if (pct >= 45) return "mdi:battery-50";
  if (pct >= 35) return "mdi:battery-40";
  if (pct >= 25) return "mdi:battery-30";
  if (pct >= 15) return "mdi:battery-20";
  if (pct >= 5) return "mdi:battery-10";
  return "mdi:battery-alert-variant-outline";
}

function batteryClass(pct) {
  if (pct == null || isNaN(pct)) return "empty";
  if (pct < 20) return "critical";
  if (pct < 40) return "low";
  return "";
}

class TailgControlCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._busy = null;
    this._note = null;
    this._timer = null;
    this._boundClick = this._onClick.bind(this);
    this._amapPromise = null;
    this._amapCfg = null;
    this._locMap = null;
    this._locMapHost = null;
    this._locMapMarker = null;
    this._locMapPos = null;
    this._locMapDark = null;
    this._locMapSeq = 0;
    this._geocode = null;
    this._geocodeSeq = 0;
    this._lastLocRefresh = 0;
    this._locRefreshTimer = null;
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
    const first = !this._hass;
    this._hass = hass;
    if (first && this.isConnected) this._scheduleLocationRefresh();
    this._render();
  }

  // 打开页面时刷新一次定位：让云端拉最新 GPS（节流 2 分钟，避免频繁请求）
  _scheduleLocationRefresh() {
    if (this._locRefreshTimer) clearTimeout(this._locRefreshTimer);
    const go = () => {
      this._locRefreshTimer = null;
      if (!this.isConnected || !this._hass) return;
      const now = Date.now();
      if (now - this._lastLocRefresh < LOC_REFRESH_MIN_MS) return;
      this._lastLocRefresh = now;
      const { tracker } = this._discover();
      if (!tracker) return;
      try {
        this._hass.callService("homeassistant", "update_entity", { entity_id: tracker }).catch(() => {});
      } catch (_) { /* ignore */ }
    };
    this._locRefreshTimer = setTimeout(go, 800);
  }

  getCardSize() {
    return 6;
  }

  disconnectedCallback() {
    if (this._timer) clearTimeout(this._timer);
    if (this._locRefreshTimer) clearTimeout(this._locRefreshTimer);
  }

  _discover() {
    const hass = this._hass;
    const result = { buttons: [], status: {}, tracker: null };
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
      } else if (id.startsWith("device_tracker.") && !result.tracker) {
        result.tracker = id;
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
      } else if (id.startsWith("device_tracker.")) {
        if (!result.tracker && name.includes("车辆位置")) result.tracker = id;
      } else if (id.startsWith("binary_sensor.")) {
        if (name.includes("通电状态")) result.status.power = id;
        else if (name.includes("防盗设防")) result.status.defence = id;
        else if (name.includes("车辆在线")) result.status.online = id;
      } else if (id.startsWith("sensor.")) {
        if (!result.status.battery && name.includes("电量")) result.status.battery = id;
        else if (!result.status.voltage && name.includes("电压")) result.status.voltage = id;
        else if (!result.status.range && name.includes("续航")) result.status.range = id;
        else if (!result.status.monthly_trip_mileage && name.includes("本月骑行总里程")) result.status.monthly_trip_mileage = id;
        else if (!result.status.latest_trip_mileage && name.includes("当月最新行程里程")) result.status.latest_trip_mileage = id;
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

  _numState(st) {
    if (!st) return null;
    const v = Number(st.state);
    return isNaN(v) ? null : v;
  }

  _isDark() {
    const h = this._hass;
    if (h && h.themes && typeof h.themes.darkMode === "boolean") return h.themes.darkMode;
    return !!(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  }

  async _amapConfig() {
    if (this._amapCfg) return this._amapCfg;
    let cfg = null;
    if (this._hass && typeof this._hass.callApi === "function") {
      try {
        const d = await this._hass.callApi("GET", "amap_map_config");
        if (d && d.amap_key) cfg = { key: d.amap_key, security_code: "", service_host: d.service_host || "" };
      } catch (_) { /* 未安装 amap_proxy 时回退卡片配置 */ }
    }
    if (!cfg && this._config && this._config.amap_key) {
      cfg = { key: this._config.amap_key, security_code: this._config.amap_security_code || "", service_host: "" };
    }
    this._amapCfg = cfg || { key: "", security_code: "", service_host: "" };
    return this._amapCfg;
  }

  _loadAmap() {
    if (window.AMap && window.AMap.Map) return Promise.resolve(window.AMap);
    if (!this._amapPromise) {
      this._amapPromise = this._amapConfig().then((cfg) => {
        if (!cfg.key) throw new Error("未配置高德 Key");
        if (cfg.service_host) window._AMapSecurityConfig = { serviceHost: cfg.service_host };
        else if (cfg.security_code && !window._AMapSecurityConfig) window._AMapSecurityConfig = { securityJsCode: cfg.security_code };
        return new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(cfg.key)}&plugin=AMap.Geocoder`;
          script.async = true;
          script.onload = () => (window.AMap && window.AMap.Map ? resolve(window.AMap) : reject(new Error("高德地图脚本加载失败")));
          script.onerror = () => reject(new Error("无法加载高德地图脚本"));
          document.head.appendChild(script);
        });
      }).catch((e) => { this._amapPromise = null; throw e; });
    }
    return this._amapPromise;
  }

  _ensureGeocoder() {
    return this._loadAmap().then((AMap) => {
      if (AMap && AMap.Geocoder) return AMap;
      return new Promise((resolve, reject) => {
        try {
          window.AMap.plugin(["AMap.Geocoder"], () => (window.AMap.Geocoder ? resolve(window.AMap) : reject(new Error("逆地理编码插件不可用"))));
        } catch (e) { reject(e); }
      });
    });
  }

  // 逆地理编码：坐标 → 中文地点名（小区/POI/道路）。先用缓存立即显示，过期后在后台重新解析。
  _maybeReverseGeocode(gcjLat, gcjLon) {
    const key = `${gcjLat.toFixed(4)},${gcjLon.toFixed(4)}`;
    const g = this._geocode;
    if (g && g.key === key && g.loading) return;
    if (g && g.key === key && !g.err && Date.now() - g.ts < GEOCODE_TTL_MS) return;
    let cached = null;
    try { cached = JSON.parse(localStorage.getItem(GEOCACHE_PREFIX + key) || "null"); } catch (_) { cached = null; }
    if (cached) {
      if (!g || g.key !== key) {
        this._geocode = { key, ...cached, ts: Date.now(), loading: false, err: "" };
        this._render();
      }
      if (Date.now() - this._geocode.ts < GEOCODE_TTL_MS) return;
    }
    // 重新解析期间保留旧地址用于显示（先显示最后一次的位置信息）
    const prev = (g && g.key === key) ? g : (cached || {});
    this._geocode = { key, ...prev, ts: prev.ts || 0, loading: true, err: "" };
    const seq = ++this._geocodeSeq;
    this._ensureGeocoder().then((AMap) => {
      if (seq !== this._geocodeSeq) return;
      try {
        const geocoder = new AMap.Geocoder({ radius: 100 });
        geocoder.getAddress([gcjLon, gcjLat], (status, result) => {
          if (seq !== this._geocodeSeq) return;
          if (status === "complete" && result && result.regeocode) {
            const r = result.regeocode;
            const comp = r.addressComponent || {};
            const pois = r.pois || [];
            const residence = pois.find((p) => /住宅|小区|商务住宅/.test(p.type || ""));
            const data = {
              address: r.formattedAddress || "",
              neighborhood: comp.neighborhood || comp.building || (residence && residence.name) || "",
              road: [comp.street, comp.streetNumber].filter(Boolean).join("") || "",
              poi: (pois[0] && pois[0].name) || "",
            };
            this._geocode = { key, ...data, ts: Date.now(), loading: false, err: "" };
            try { localStorage.setItem(GEOCACHE_PREFIX + key, JSON.stringify(data)); } catch (_) { /* ignore */ }
          } else {
            this._geocode = { key, loading: false, address: "", err: "geocode-" + status };
          }
          this._render();
        });
      } catch (e) {
        if (seq === this._geocodeSeq) { this._geocode = { key, loading: false, address: "", err: String(e && e.message || e) }; }
      }
    }).catch(() => {
      if (seq === this._geocodeSeq) { this._geocode = { key, loading: false, address: "", err: "no-amap-key" }; }
    });
  }

  // 车辆当前位置：device_tracker 属性经纬度（WGS-84）并换算为 GCJ-02 供高德使用
  _trackerPos(trackerId) {
    const hass = this._hass;
    if (!hass || !trackerId) return null;
    const st = (hass.states || {})[trackerId];
    const attrs = (st && st.attributes) || {};
    const lat = Number(attrs.latitude);
    const lon = Number(attrs.longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
    const [gcjLat, gcjLon] = wgs84ToGcj02(lat, lon);
    return { lat, lon, gcjLat, gcjLon };
  }

  // 定位块：只读小地图缩略图，点击整块跳转到地图仪表盘（默认 /map/map）
  _mountLocMap() {
    const slot = this.shadowRoot && this.shadowRoot.querySelector(".loc-map-canvas");
    if (!slot) return;
    const pos = this._trackerPos(this._trackerId);
    if (!pos) return;
    if (!this._locMapHost) {
      this._locMapHost = document.createElement("div");
      this._locMapHost.className = "loc-map-host";
      this._locMapHost.setAttribute("aria-hidden", "true");
    }
    slot.appendChild(this._locMapHost);
    const key = `${pos.lat.toFixed(5)},${pos.lon.toFixed(5)}`;
    const dark = this._isDark();
    const ll = [pos.gcjLon, pos.gcjLat];
    if (this._locMap) {
      try {
        if (key !== this._locMapPos) {
          this._locMapPos = key;
          if (this._locMapMarker) this._locMapMarker.setPosition(ll);
          this._locMap.setCenter(ll);
        }
        if (dark !== this._locMapDark) {
          this._locMapDark = dark;
          this._locMap.setMapStyle(dark ? "amap://styles/dark" : "amap://styles/normal");
        }
      } catch (_) { /* ignore */ }
      return;
    }
    const seq = ++this._locMapSeq;
    this._loadAmap().then((AMap) => {
      if (seq !== this._locMapSeq || !this.isConnected || !this._locMapHost || !AMap || !AMap.Map || this._locMap) return;
      try {
        const map = new AMap.Map(this._locMapHost, {
          zoom: 16,
          center: ll,
          viewMode: "2D",
          dragEnable: false,
          zoomEnable: false,
          doubleClickZoom: false,
          scrollWheel: false,
          keyboardEnable: false,
          rotateEnable: false,
          resizeEnable: false,
          animate: false,
        });
        try { map.setMapStyle(dark ? "amap://styles/dark" : "amap://styles/normal"); } catch (_) { /* ignore */ }
        const marker = new AMap.Marker({
          position: ll,
          offset: new AMap.Pixel(-28, -44),
          content: '<div class="loc-map-pin"><img class="loc-map-vehicle" src="/local/tailg/e-moped.svg" alt="" draggable="false"></div>',
          zIndex: 120,
        });
        map.add(marker);
        this._locMap = map;
        this._locMapMarker = marker;
        this._locMapPos = key;
        this._locMapDark = dark;
      } catch (err) {
        console.warn("[tailg-control-card] mini map init failed:", err);
      }
    }).catch(() => { /* 无高德配置时保留占位背景 */ });
  }

  _render() {
    const root = this.shadowRoot.getElementById("root");
    if (!root || !this._hass) return;
    const states = this._hass.states || {};
    const { buttons, status, tracker } = this._discover();
    this._trackerId = tracker;
    const stateOf = (key) => (status[key] ? states[status[key]] : null);
    const power = stateOf("power");
    const defence = stateOf("defence");
    const online = stateOf("online");
    const battery = stateOf("battery");
    const gps = stateOf("gps_report_time");

    const batteryPct = this._numState(battery);
    const onlineOn = online && online.state === "on";

    // Vehicle name: friendly name of the battery sensor minus the "电量" suffix.
    let vehicleName = (this._config && this._config.name) || "";
    if (!vehicleName) {
      const fn = (battery && battery.attributes && battery.attributes.friendly_name) ||
        (power && power.attributes && power.attributes.friendly_name) || "";
      vehicleName = String(fn).replace(/\s*(电量|通电状态|电池电压|车辆在线|车辆状态|车辆位置)$/, "").trim() || "台铃电动车";
    }

    const title = (this._config && this._config.title) || "";
    const subBits = [];
    if (online) subBits.push(onlineOn ? "在线" : "离线");
    if (gps) {
      const ago = this._timeAgo(gps.last_reported || gps.last_updated);
      subBits.push(`定位 ${this._fmtClock(gps.state)}${ago ? " (" + ago + ")" : ""}`);
    }

    const pills = [];
    if (power) {
      const on = power.state === "on";
      pills.push({
        icon: "mdi:power",
        label: "通电",
        value: on ? "已通电" : power.state === "off" ? "未通电" : "未知",
        cls: on ? "good" : "muted",
      });
    }
    if (defence) {
      const on = defence.state === "on";
      pills.push({
        icon: on ? "mdi:shield-check" : "mdi:shield-off-outline",
        label: "防盗",
        value: on ? "已设防" : defence.state === "off" ? "已解锁" : "未知",
        cls: on ? "warn" : "good",
      });
    }
    if (online) {
      pills.push({
        icon: onlineOn ? "mdi:wifi" : "mdi:wifi-off",
        label: "连接",
        value: onlineOn ? "在线" : online.state === "off" ? "离线" : "未知",
        cls: onlineOn ? "good" : "muted",
      });
    }

    const metricsHtml = METRIC_KEYS.map(([key, label, fallbackUnit]) => {
      const st = stateOf(key);
      const val = this._numState(st);
      const unit = (st && st.attributes && st.attributes.unit_of_measurement) || fallbackUnit;
      const shown = val == null ? "—" : (Math.round(val * 10) / 10).toString();
      return `<div class="metric">
        <div class="metric-value">${shown}<small>${shown === "—" ? "" : unit}</small></div>
        <div class="metric-label">${label}</div>
      </div>`;
    }).join("");

    const noteHtml = this._note
      ? `<div class="note ${this._note.ok ? "ok" : "err"}">${this._note.text}</div>`
      : "";

    const buttonsHtml = buttons.length
      ? buttons
          .map((b) => {
            const st = states[b.id];
            const label =
              (st && st.attributes && st.attributes.friendly_name
                ? String(st.attributes.friendly_name).split(" ").pop().replace(/^远程/, "")
                : "") || BUTTON_LABELS[b.key] || b.key;
            const busy = this._busy === b.id;
            return `<button data-entity="${b.id}" class="act ${b.key}${busy ? " busy" : ""}" ${
              this._busy ? "disabled" : ""
            }>
              <ha-icon icon="${BUTTON_ICONS[b.key] || "mdi:gesture-tap-button"}"></ha-icon>
              <span>${busy ? "发送中…" : label}</span>
            </button>`;
          })
          .join("")
      : `<div class="empty">未找到台铃按钮实体。请确认 TAILG Smart 集成已加载，或在卡片配置里指定 device_id。</div>`;

    const mapUrl = (this._config && this._config.map_url) || DEFAULT_MAP_URL;
    const trackerSt = tracker ? states[tracker] : null;
    const isHome = !!(trackerSt && trackerSt.state === "home");
    const pos = this._trackerPos(tracker);
    // 左上角定位标签：按 zone.home 判定在家则只显示「在家」，否则显示逆地理编码地点名
    // （先直接用最后一次的位置信息/缓存显示，刷新与解析完成后再更新）
    let locLabel = "";
    if (isHome) {
      locLabel = "在家";
    } else if (pos) {
      this._maybeReverseGeocode(pos.gcjLat, pos.gcjLon);
      const g = this._geocode || {};
      locLabel = g.neighborhood || g.poi || g.road || g.address || "";
      if (!locLabel) locLabel = g.err ? "定位未知" : "定位中…";
    } else {
      locLabel = "暂无定位数据";
    }
    const locBlock = `<a class="loc-map${pos ? "" : " no-pos"}" href="${esc(mapUrl)}" title="在地图中查看当前位置">
      <div class="loc-map-canvas" aria-hidden="true"></div>
      <span class="loc-map-meta${isHome ? " home" : ""}"><ha-icon icon="${isHome ? "mdi:home-map-marker" : "mdi:map-marker"}"></ha-icon>${esc(locLabel)}</span>
      <span class="loc-map-go">查看地图<ha-icon icon="mdi:chevron-right"></ha-icon></span>
    </a>`;

    root.innerHTML = `
      <ha-card>
        <div class="header">
          <div class="header-icon"><ha-icon icon="mdi:moped-electric"></ha-icon></div>
          <div class="header-title">
            <div class="header-name">${title || vehicleName}</div>
            <div class="header-sub">
              <span class="status-dot ${onlineOn ? "online" : ""}"></span>
              <span>${subBits.join(" · ") || "状态未知"}</span>
            </div>
          </div>
          <div class="battery-badge ${batteryClass(batteryPct)}">
            <ha-icon icon="${batteryIcon(batteryPct)}"></ha-icon>
            <span class="pct">${batteryPct != null ? batteryPct + "%" : "--"}</span>
          </div>
        </div>

        <div class="metrics">${metricsHtml}</div>

        <div class="pills">
          ${pills
            .map(
              (p) =>
                `<div class="pill"><ha-icon icon="${p.icon}"></ha-icon><span class="pill-v ${p.cls}">${p.value}</span><span class="pill-k">${p.label}</span></div>`
            )
            .join("")}
        </div>

        <div class="btns">${buttonsHtml}</div>
        ${locBlock}
        ${noteHtml}
      </ha-card>
    `;
    this._mountLocMap();
  }

  async _onClick(ev) {
    const btn = ev.target && ev.target.closest ? ev.target.closest("button[data-entity]") : null;
    if (!btn || this._busy || !this._hass) return;
    const entityId = btn.getAttribute("data-entity");
    const label = (btn.textContent || "").trim();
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
      border-radius: var(--ha-card-border-radius, 16px);
      border: 1px solid var(--divider-color, rgba(127,127,127,.25));
      box-shadow: var(--ha-card-box-shadow, none);
      padding: 16px;
      font-family: var(--paper-font-body1_-_font-family, inherit);
    }
    .header { display: flex; align-items: center; gap: 12px; padding-bottom: 12px; margin-bottom: 12px; border-bottom: 1px solid var(--divider-color, rgba(127,127,127,.25)); }
    .header-icon { width: 42px; height: 42px; display: flex; align-items: center; justify-content: center; border-radius: 50%; flex: 0 0 auto; color: #fff; background: linear-gradient(135deg, #3b82f6, #2563eb); box-shadow: 0 2px 8px rgba(37,99,235,.35); }
    .header-icon ha-icon { --mdc-icon-size: 24px; }
    .header-title { flex: 1; min-width: 0; }
    .header-name { font-size: 16px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .header-sub { margin-top: 3px; font-size: 12px; color: var(--secondary-text-color, #6b7280); display: flex; align-items: center; gap: 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--disabled-text-color, #9ca3af); display: inline-block; flex: 0 0 auto; }
    .status-dot.online { background: #22c55e; box-shadow: 0 0 0 3px rgba(34,197,94,.2); }
    .battery-badge { display: flex; flex-direction: column; align-items: center; gap: 2px; flex: 0 0 auto; min-width: 46px; color: var(--primary-text-color, #1a1a1a); }
    .battery-badge ha-icon { --mdc-icon-size: 24px; }
    .battery-badge .pct { font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1; }
    .battery-badge.low { color: #f59e0b; }
    .battery-badge.critical { color: #ef4444; }
    .battery-badge.empty { color: var(--secondary-text-color, #6b7280); }
    .metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 12px; }
    .metric { text-align: center; padding: 8px 4px; border-radius: 10px; background: var(--secondary-background-color, rgba(127,127,127,.08)); }
    .metric-value { font-size: 19px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.15; }
    .metric-value small { font-size: 11px; font-weight: 400; color: var(--secondary-text-color, #6b7280); margin-left: 2px; }
    .metric-label { margin-top: 2px; font-size: 11px; color: var(--secondary-text-color, #6b7280); }
    .pills { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
    .pill { flex: 1 1 0; min-width: 92px; display: flex; align-items: center; justify-content: center; gap: 5px; padding: 6px 8px; border-radius: 999px; background: var(--secondary-background-color, rgba(127,127,127,.08)); font-size: 12px; }
    .pill ha-icon { --mdc-icon-size: 16px; color: var(--secondary-text-color, #6b7280); }
    .pill-v { font-weight: 600; }
    .pill-k { color: var(--secondary-text-color, #6b7280); }
    .good { color: var(--success-color, #22c55e); }
    .warn { color: var(--warning-color, #f59e0b); }
    .muted { color: var(--secondary-text-color, #6b7280); }
    .btns { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; padding-top: 12px; border-top: 1px solid var(--divider-color, rgba(127,127,127,.25)); }
    @media (min-width: 560px) { .btns { grid-template-columns: repeat(6, 1fr); } }
    button.act { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 4px; font-size: 12px; font-weight: 600; cursor: pointer; border-radius: 10px; color: var(--primary-text-color, #1a1a1a); border: 1px solid var(--divider-color, rgba(127,127,127,.35)); background: var(--secondary-background-color, rgba(127,127,127,.08)); transition: transform .06s ease, filter .15s ease; -webkit-tap-highlight-color: transparent; }
    button.act ha-icon { --mdc-icon-size: 20px; }
    button.act:hover { filter: brightness(0.96); }
    button.act:active { transform: scale(.97); }
    button.act:disabled { opacity: .45; cursor: not-allowed; }
    button.lock { border-color: rgba(245,158,11,.55); }
    button.unlock { border-color: rgba(34,197,94,.55); }
    button.start { border-color: rgba(59,130,246,.55); }
    button.stop { border-color: rgba(239,68,68,.55); }
    .loc-map { position: relative; display: block; margin-top: 12px; height: 116px; border-radius: 14px; overflow: hidden; text-decoration: none; color: inherit; border: 1px solid var(--divider-color, rgba(127,127,127,.3)); background: linear-gradient(135deg, rgba(59,130,246,.12), var(--secondary-background-color, rgba(127,127,127,.08))); }
    .loc-map-canvas { position: absolute; inset: 0; pointer-events: none; }
    .loc-map-host { position: absolute; inset: 0; }
    .loc-map-pin { pointer-events: none; filter: drop-shadow(0 3px 5px rgba(4,12,28,.45)); }
    .loc-map-vehicle { width: 56px; height: auto; display: block; }
    .loc-map-meta { position: absolute; left: 8px; top: 8px; display: inline-flex; align-items: center; gap: 3px; max-width: calc(100% - 16px); padding: 4px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; color: var(--primary-text-color, #1a1a1a); background: color-mix(in srgb, var(--ha-card-background, #fff) 82%, transparent); backdrop-filter: blur(6px); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .loc-map-meta ha-icon { --mdc-icon-size: 13px; color: #1f8fff; flex: 0 0 auto; }
    .loc-map-meta.home { color: var(--success-color, #22c55e); }
    .loc-map-meta.home ha-icon { color: var(--success-color, #22c55e); }
    .loc-map-go { position: absolute; right: 8px; bottom: 8px; display: inline-flex; align-items: center; gap: 1px; padding: 4px 7px 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; color: #fff; background: rgba(31,143,255,.9); box-shadow: 0 4px 12px -6px rgba(0,0,0,.5); }
    .loc-map-go ha-icon { --mdc-icon-size: 14px; }
    .loc-map:hover { filter: brightness(.98); }
    .note { margin-top: 10px; font-size: 12.5px; padding: 6px 10px; border-radius: 10px; }
    .note.ok { background: rgba(34,197,94,.15); color: var(--success-color, #16a34a); }
    .note.err { background: rgba(239,68,68,.15); color: var(--error-color, #c62828); }
    .empty { font-size: 12.5px; color: var(--secondary-text-color, #6b7280); grid-column: 1 / -1; }
  `;
}

if (!customElements.get("tailg-control-card")) {
  customElements.define("tailg-control-card", TailgControlCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "tailg-control-card",
    name: "台铃远程控制",
    description: "台铃电动车状态（电量/续航/电压/在线）与远程控制按钮（自动发现实体）",
    preview: true,
  });
}
