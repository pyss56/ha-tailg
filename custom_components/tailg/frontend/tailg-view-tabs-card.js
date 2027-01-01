/**
 * tailg-view-tabs-card — 台铃仪表板页内胶囊页签
 *
 * 放在视图卡片列表首位，渲染「控制 / 行程」胶囊页签（参照 byd-china-card 的页签样式），
 * 点击后通过 history.pushState 切换到对应原生视图；同时隐藏 HA 标题行的原生页签条
 * （离开本仪表板自动恢复）。默认配置即可使用，也可用 tabs/base 覆盖。
 *
 * 例：{ type: 'custom:tailg-view-tabs-card' }
 *     { type: 'custom:tailg-view-tabs-card', base: 'tailg-control',
 *       tabs: [{path: 'control', label: '控制', icon: 'mdi:gamepad-variant'}, ...] }
 */
const CARD_VERSION = '0.1.0';

const DEFAULT_BASE = 'tailg-control';
const DEFAULT_TABS = [
  { path: 'control', label: '控制', icon: 'mdi:gamepad-variant' },
  { path: 'trips', label: '行程', icon: 'mdi:history' },
];

let activeInstances = 0;

class TailgViewTabsCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this._boundLoc = () => this._render();
    this._nativeTabStyle = null;
    this._nativeTabTimer = null;
  }

  setConfig(config) {
    this._config = {
      base: (config && config.base) || DEFAULT_BASE,
      tabs: Array.isArray(config && config.tabs) && config.tabs.length ? config.tabs : DEFAULT_TABS,
      hide_native: !config || config.hide_native !== false,
    };
    if (this.isConnected) this._render();
  }

  set hass(hass) { this._hass = hass; }

  connectedCallback() {
    activeInstances += 1;
    window.addEventListener('location-changed', this._boundLoc);
    window.addEventListener('popstate', this._boundLoc);
    if (this._config && this._config.hide_native) this._hideNativeTabStrip();
    this._render();
  }

  disconnectedCallback() {
    window.removeEventListener('location-changed', this._boundLoc);
    window.removeEventListener('popstate', this._boundLoc);
    activeInstances = Math.max(0, activeInstances - 1);
    if (activeInstances === 0) this._restoreNativeTabStrip();
  }

  getCardSize() { return 1; }
  static getStubConfig() { return { type: 'custom:tailg-view-tabs-card' }; }

  _currentPath() {
    const seg = location.pathname.split('/').filter(Boolean);
    const i = seg.indexOf(this._config.base);
    return i >= 0 ? (seg[i + 1] || '') : '';
  }

  _render() {
    if (!this._config) return;
    const cur = this._currentPath();
    const pills = this._config.tabs.map((t) => `
      <button class="tab ${t.path === cur ? 'active' : ''}" data-path="${t.path}" title="${t.label}">
        <ha-icon icon="${t.icon}"></ha-icon><span>${t.label}</span>
      </button>`).join('');
    this.shadowRoot.innerHTML = `<style>
      :host { display: block; }
      .tabs { display: flex; gap: 6px; padding: 6px; background: var(--card-background-color, #fff);
              border-radius: 18px; box-shadow: var(--ha-card-box-shadow, 0 2px 6px rgba(0,0,0,.08)); }
      .tab { flex: 1 1 0; min-width: 0; display: flex; align-items: center; justify-content: center; gap: 6px;
             padding: 10px 8px; border: none; border-radius: 14px; cursor: pointer;
             background: transparent; color: var(--primary-text-color, #444);
             font-size: 14px; font-weight: 600; font-family: inherit; transition: background .15s, color .15s; }
      .tab:hover { background: rgba(43,124,255,.08); }
      .tab:active { transform: scale(.97); }
      .tab.active { background: linear-gradient(135deg, #2b7cff, #1e63e6); color: #fff; }
      .tab ha-icon { --mdc-icon-size: 18px; }
      @media (max-width: 450px) { .tab { padding: 9px 4px; font-size: 13px; } .tab ha-icon { --mdc-icon-size: 16px; } }
    </style>
    <div class="tabs">${pills}</div>`;
    this.shadowRoot.querySelectorAll('.tab').forEach((el) => {
      el.addEventListener('click', () => {
        const base = this._config.base;
        history.pushState(null, '', `/${base}/${el.dataset.path}`);
        window.dispatchEvent(new Event('location-changed'));
      });
    });
  }

  _hideNativeTabStrip() {
    if (this._nativeTabStyle || this._nativeTabTimer || typeof document === 'undefined') return;
    const findHost = (root) => {
      if (root.querySelector && root.querySelector('ha-tab-group')) return root;
      for (const e of root.querySelectorAll('*')) {
        if (e.shadowRoot) { const r = findHost(e.shadowRoot); if (r) return r; }
      }
      return null;
    };
    const attempt = (n) => {
      this._nativeTabTimer = null;
      if (!this.isConnected || activeInstances === 0 || this._nativeTabStyle) return;
      const sr = findHost(document);
      if (sr) {
        const st = document.createElement('style');
        st.id = 'tailg-hide-native-tabs';
        st.textContent = 'ha-tab-group { display: none !important; }';
        try { sr.appendChild(st); this._nativeTabStyle = st; } catch (_) { /* ignore */ }
      } else if (n > 0) {
        this._nativeTabTimer = setTimeout(() => attempt(n - 1), 800);
      }
    };
    attempt(12);
  }

  _restoreNativeTabStrip() {
    if (this._nativeTabTimer) { clearTimeout(this._nativeTabTimer); this._nativeTabTimer = null; }
    if (this._nativeTabStyle) {
      try { this._nativeTabStyle.remove(); } catch (_) { /* ignore */ }
      this._nativeTabStyle = null;
    }
  }
}

customElements.define('tailg-view-tabs-card', TailgViewTabsCard);
console.info(`tailg-view-tabs-card ${CARD_VERSION} loaded`);
