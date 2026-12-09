/*
 * Solar AI — first-party Lovelace cards.
 *
 * Plain web components, zero framework/CDN dependency (not even HA's bundled
 * lit — this file is entirely self-contained, matching the integration's own
 * local-polling, no-external-calls design). Ships inside the integration's
 * own `www/` folder and is auto-registered by `frontend.py`; no manual
 * "Settings > Dashboards > Resources" step, unlike the third-party cards it
 * replaces (mushroom, apexcharts-card, power-flow-card-plus, card-mod).
 *
 * Four element types:
 *   solar-ai-status-card       energy flow + mode + price/savings hero
 *   solar-ai-mode-picker-card  EV charge-mode button row
 *   solar-ai-chart-card        declarative line/bar chart (hand-rolled SVG)
 *   solar-ai-grid-card         24-cell hour grid: toggle / heatmap / timeline
 */
(function () {
  'use strict';

  console.info('%c SOLAR AI CARDS %c v1.13.6 loading… ', 'color:white;background:#BA7517;font-weight:bold;', 'color:#BA7517;background:white;font-weight:bold;');

  // ---------------------------------------------------------------- helpers

  function fireEvent(el, type, detail) {
    el.dispatchEvent(new CustomEvent(type, {
      detail, bubbles: true, composed: true,
    }));
  }

  function moreInfo(el, entityId) {
    if (!entityId) return;
    fireEvent(el, 'hass-more-info', { entityId });
  }

  // Setting-explainer popup (v0.75.14, fixed v0.75.16). A fresh <ha-dialog>
  // is created and appended to the document body on every open, then removed
  // on close — ha-dialog (HA's bundled mwc-dialog wrapper) is already a
  // registered custom element once the HA frontend has loaded, so this needs
  // no import or extra registration step, matching the file's zero-dependency
  // design. v0.75.14 originally reused one dialog instance across opens; that
  // left it unable to reopen after the first close (reported live: only the
  // first "?" worked, every subsequent one needed a full page reload).
  // Create-fresh/remove-on-close sidesteps whatever internal open/close state
  // the shared instance was getting stuck in.
  function showHelpDialog(hass, title, text) {
    const closeLabel = hass && hass.language && hass.language.slice(0, 2) === 'da' ? 'Luk' : 'Close';
    const dlg = document.createElement('ha-dialog');
    dlg.heading = title;
    dlg.innerHTML = `
      <div style="min-width:240px;max-width:420px;font-size:14px;line-height:1.6;color:var(--primary-text-color);padding:4px 2px 8px;white-space:pre-line;">${escapeHtml(text)}</div>
      <mwc-button slot="primaryAction" data-sa-help-close>${escapeHtml(closeLabel)}</mwc-button>
    `;
    const remove = () => dlg.remove();
    dlg.addEventListener('closed', remove);
    dlg.addEventListener('click', (e) => {
      if (e.target && e.target.closest && e.target.closest('[data-sa-help-close]')) {
        if (typeof dlg.close === 'function') dlg.close();
        else dlg.open = false;
      }
    });
    document.body.appendChild(dlg);
    dlg.open = true;
  }

  function navigate(path) {
    if (!path) return;
    history.pushState(null, '', path);
    fireEvent(window, 'location-changed', { replace: false });
  }

  function callService(hass, domain, service, data) {
    hass.callService(domain, service, data || {});
  }

  function state(hass, entityId) {
    const st = hass && entityId ? hass.states[entityId] : undefined;
    return st ? st.state : undefined;
  }

  function num(hass, entityId, fallback) {
    const s = state(hass, entityId);
    const n = parseFloat(s);
    return Number.isFinite(n) ? n : (fallback === undefined ? 0 : fallback);
  }

  function attr(hass, entityId, key, fallback) {
    const st = hass && entityId ? hass.states[entityId] : undefined;
    if (!st || !st.attributes || !(key in st.attributes)) return fallback;
    return st.attributes[key];
  }

  // The currency in an entity's unit, e.g. "PLN/kWh" -> "PLN". Solar AI's
  // money sensors carry the currency chosen in its settings.
  function currency(hass, entityId) {
    const unit = attr(hass, entityId, 'unit_of_measurement', '');
    return escapeHtml(String(unit || '').split('/')[0].trim());
  }

  function fmt(n, decimals) {
    if (!Number.isFinite(n)) return '–';
    return n.toFixed(decimals === undefined ? 1 : decimals);
  }

  function sig(hass, entityIds) {
    let s = '';
    for (const id of entityIds) {
      if (!id) continue;
      const st = hass.states[id];
      s += id + ':' + (st ? st.state + JSON.stringify(st.attributes) : '_') + '|';
    }
    return s;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  // v1.39.0 — the entity id of one of Solar AI's own entities, found by its
  // translation key in the entity registry. Entity ids depend on the language
  // and device name the install was set up with; translation keys do not.
  function solarAiEntityId(hass, domain, key) {
    const reg = hass && hass.entities;
    if (!reg) return null;
    for (const e of Object.values(reg)) {
      if (e && e.platform === 'battery_arbitrage' && e.translation_key === key
          && String(e.entity_id).startsWith(domain + '.')) return e.entity_id;
    }
    return null;
  }

  // The configured entity when it exists, otherwise Solar AI's entity with that
  // translation key, otherwise the configured id unchanged.
  function resolveEntityId(hass, configured, domain, key) {
    if (configured && hass && hass.states && hass.states[configured]) return configured;
    return solarAiEntityId(hass, domain, key) || configured || null;
  }

  // -------------------------------------------------- card style (v1.14.0)
  // "Native Solar AI", "Rounded theme" or (v1.33.0) a built-in theme with its
  // own colours, chosen via select.solar_ai_card_style
  // (Indstillinger). The select entity_id is language-dependent (en/da), so we
  // probe both known ids. Colours keep coming from the active HA theme in both
  // styles; ROUNDED only changes radius/surface/accents. Applied centrally by
  // SolarAiBaseCard so the whole bundle re-skins from one place.
  const CARD_STYLE_ENTITY_IDS = ['select.solar_ai_card_style', 'select.solar_ai_kortstil'];

  function cardStyleEntityId(hass) {
    if (!hass || !hass.states) return null;
    for (const id of CARD_STYLE_ENTITY_IDS) if (hass.states[id]) return id;
    return null;
  }

  // v1.33.0 — built-in themes. Each sets the Home Assistant colour variables
  // the cards draw with (so every element follows) plus radius and border.
  // The page background between cards still follows the Home Assistant theme.
  const SAI_THEMES = {
    control_room: {
      violet: 'oklch(0.75 0.12 300)', radius: '20px', radiusSm: '12px', border: '1px solid rgba(255,255,255,0.08)',
      vars: {
        '--ha-card-background': '#1b1f2a', '--card-background-color': '#1b1f2a',
        '--secondary-background-color': '#252a37', '--primary-text-color': '#e8eaf0',
        '--secondary-text-color': '#9aa3b5', '--disabled-text-color': '#5f6878',
        '--divider-color': 'rgba(255,255,255,0.10)', '--primary-color': 'oklch(0.78 0.14 55)',
        '--success-color': 'oklch(0.78 0.16 150)', '--warning-color': 'oklch(0.80 0.14 75)',
        '--error-color': 'oklch(0.68 0.19 25)', '--info-color': 'oklch(0.78 0.12 220)',
      },
    },
    daylight: {
      violet: '#8250df', radius: '16px', radiusSm: '10px', border: '1px solid #d0d7de',
      vars: {
        '--ha-card-background': '#ffffff', '--card-background-color': '#ffffff',
        '--secondary-background-color': '#f6f8fa', '--primary-text-color': '#1f2328',
        '--secondary-text-color': '#57606a', '--disabled-text-color': '#8c959f',
        '--divider-color': '#d0d7de', '--primary-color': '#0969da',
        '--success-color': '#1a7f37', '--warning-color': '#9a6700',
        '--error-color': '#cf222e', '--info-color': '#0969da',
      },
    },
    nordic: {
      violet: '#b48ead', radius: '14px', radiusSm: '8px', border: '1px solid rgba(236,239,244,0.10)',
      vars: {
        '--ha-card-background': '#2e3440', '--card-background-color': '#2e3440',
        '--secondary-background-color': '#3b4252', '--primary-text-color': '#eceff4',
        '--secondary-text-color': '#a5adbb', '--disabled-text-color': '#6b7385',
        '--divider-color': 'rgba(236,239,244,0.12)', '--primary-color': '#88c0d0',
        '--success-color': '#a3be8c', '--warning-color': '#ebcb8b',
        '--error-color': '#bf616a', '--info-color': '#81a1c1',
      },
    },
    high_contrast: {
      violet: '#e040fb', radius: '8px', radiusSm: '4px', border: '2px solid #ffffff',
      vars: {
        '--ha-card-background': '#000000', '--card-background-color': '#000000',
        '--secondary-background-color': '#1a1a1a', '--primary-text-color': '#ffffff',
        '--secondary-text-color': '#d6d6d6', '--disabled-text-color': '#9e9e9e',
        '--divider-color': 'rgba(255,255,255,0.45)', '--primary-color': '#ffd400',
        '--success-color': '#00e676', '--warning-color': '#ffd400',
        '--error-color': '#ff5252', '--info-color': '#40c4ff',
      },
    },
    // Glass: translucent frosted cards. Each card carries its own soft blue
    // and amber glow under the tint, so it reads as glass on a flat Home
    // Assistant background too; over a wallpaper the backdrop blur shows it.
    glass: {
      violet: '#bf5af2', radius: '22px', radiusSm: '14px',
      border: '1px solid rgba(255,255,255,0.14)',
      surface: 'linear-gradient(160deg, rgba(255,255,255,0.12) 0%, rgba(255,255,255,0.02) 45%), '
        + 'radial-gradient(120% 140% at 0% 0%, rgba(64,110,180,0.38), transparent 60%), '
        + 'radial-gradient(120% 140% at 100% 100%, rgba(170,105,60,0.26), transparent 60%), '
        + 'rgba(16,22,36,0.62)',
      backdrop: 'blur(18px) saturate(150%)',
      shadow: '0 8px 32px rgba(0,0,0,0.35), inset 0 1px 0 rgba(255,255,255,0.10)',
      mobile: { radius: '16px', backdrop: 'blur(10px) saturate(140%)', shadow: '0 4px 16px rgba(0,0,0,0.30), inset 0 1px 0 rgba(255,255,255,0.10)' },
      vars: {
        '--ha-card-background': 'rgba(16,22,36,0.62)', '--card-background-color': 'rgba(255,255,255,0.06)',
        '--secondary-background-color': 'rgba(255,255,255,0.08)', '--primary-text-color': '#ffffff',
        '--secondary-text-color': 'rgba(255,255,255,0.68)', '--disabled-text-color': 'rgba(255,255,255,0.40)',
        '--divider-color': 'rgba(255,255,255,0.12)', '--primary-color': '#64d2ff',
        '--success-color': '#30d158', '--warning-color': '#ff9f0a',
        '--error-color': '#ff453a', '--info-color': '#64d2ff',
      },
    },
  };

  function getCardStyle(hass) {
    const id = cardStyleEntityId(hass);
    const s = id ? hass.states[id].state : null;
    if (s === 'rounded' || (s && SAI_THEMES[s])) return s;
    return 'native';
  }

  // Shadow-root CSS injected per card. Native = no overrides (HA defaults).
  // Rounded = larger radius + subtle border on the outer ha-card, plus
  // control-room accent custom properties that themed inner elements can use.
  function cardStyleCss(mode) {
    const theme = SAI_THEMES[mode];
    if (theme) {
      const vars = Object.entries(theme.vars).map(([k, v]) => `${k}: ${v};`).join('\n        ');
      return `
      :host {
        ${vars}
        --sai-radius: ${theme.radius};
        --sai-radius-sm: ${theme.radiusSm};
        --ha-card-border-radius: ${theme.radiusSm};
        --sai-accent-amber: var(--warning-color);
        --sai-accent-blue: var(--info-color);
        --sai-accent-green: var(--success-color);
        --sai-accent-violet: ${theme.violet};
        color: var(--primary-text-color);
      }
      ha-card {
        background: ${theme.surface || 'var(--ha-card-background)'} !important;
        color: var(--primary-text-color) !important;
        border-radius: var(--sai-radius) !important;
        border: ${theme.border} !important;
        ${theme.backdrop ? `backdrop-filter: ${theme.backdrop}; -webkit-backdrop-filter: ${theme.backdrop};` : ''}
        ${theme.shadow ? `box-shadow: ${theme.shadow} !important;` : ''}
      }
      ${theme.mobile ? `@media (max-width: 600px) {
        :host { --sai-radius: ${theme.mobile.radius}; }
        ha-card {
          backdrop-filter: ${theme.mobile.backdrop}; -webkit-backdrop-filter: ${theme.mobile.backdrop};
          box-shadow: ${theme.mobile.shadow} !important;
        }
      }` : ''}
    `;
    }
    if (mode !== 'rounded') return '';
    return `
      :host {
        --sai-radius: 20px;
        --sai-radius-sm: 12px;
        --sai-accent-amber: oklch(0.78 0.14 55);
        --sai-accent-blue: oklch(0.78 0.12 220);
        --sai-accent-green: oklch(0.78 0.16 150);
        --sai-accent-violet: oklch(0.75 0.12 300);
      }
      ha-card {
        border-radius: var(--sai-radius) !important;
        border: 1px solid var(--divider-color) !important;
      }
    `;
  }

  // ---------------------------------------------------------- localization
  //
  // The dashboard YAML is language-forked (dashboard_en.yaml / dashboard_da.yaml,
  // picked at load time by hass.config.language), but this JS bundle is shared
  // by both — so UI chrome strings the elements draw themselves (not passed in
  // via config) need their own small translation table, keyed off hass.language,
  // to avoid silently forcing English inside an otherwise-Danish dashboard.
  const L10N = {
    en: {
      house_load: 'House load', solar: 'Solar', battery: 'Battery', grid: 'Grid', ev: 'EV',
      selling: 'Selling', buying: 'Buying', buy_now: 'Buy now', sell_now: 'Sell now',
      saved_today: 'Saved today', solar_today: 'Solar today', tomorrow: 'Tomorrow',
      floor: 'floor', starting_in: (s) => `Starting in ${s}s`,
      ev_stops_in: (s) => `EV stops in ${s}s — low sun`, charge_mode: 'Charge mode',
      battery_charging: 'Charging', battery_discharging: 'Discharging',
      ev_connected_label: 'Connected', ev_disconnected_label: 'Not connected',
      charge_start: 'Start charging the battery', charge_stop: 'Stop charging',
      charge_running: 'Charging from the grid', charge_idle: 'Force Charge, whatever the price',
      charge_busy: 'Exporting — stop that first',
    },
    da: {
      house_load: 'Husforbrug', solar: 'Sol', battery: 'Batteri', grid: 'Elnet', ev: 'EV',
      selling: 'Sælger', buying: 'Køber', buy_now: 'Køb nu', sell_now: 'Salg nu',
      saved_today: 'Sparet i dag', solar_today: 'Sol i dag', tomorrow: 'I morgen',
      floor: 'gulv', starting_in: (s) => `Starter om ${s}s`,
      ev_stops_in: (s) => `EV stopper om ${s}s — lav sol`, charge_mode: 'Opladningstilstand',
      battery_charging: 'Oplader', battery_discharging: 'Aflader',
      ev_connected_label: 'Tilsluttet', ev_disconnected_label: 'Ikke tilsluttet',
      charge_start: 'Start opladning af batteriet', charge_stop: 'Stop opladning',
      charge_running: 'Oplader fra elnettet', charge_idle: 'Tvungen opladning uanset pris',
      charge_busy: 'Sælger — stop det først',
    },
  };

  function t(hass, key, ...args) {
    const lang = (hass && hass.language && L10N[hass.language.slice(0, 2)]) ? hass.language.slice(0, 2) : 'en';
    const table = L10N[lang] || L10N.en;
    const entry = key in table ? table[key] : (L10N.en[key] || key);
    return typeof entry === 'function' ? entry(...args) : entry;
  }

  const BASE_CSS = `
    :host { display: block; width: 100%; box-sizing: border-box; }
    ha-card { width: 100%; box-sizing: border-box; padding: 16px; }
    .sa-inner { max-width: 900px; margin: 0 auto; }
    .row { display: flex; align-items: center; justify-content: space-between; }
    .muted { color: var(--secondary-text-color); }
    .tile {
      background: var(--secondary-background-color, rgba(127,127,127,0.08));
      border-radius: var(--ha-card-border-radius, 12px);
      padding: 12px 8px;
      text-align: center;
    }
    /* Labels on top of .tile's own background tint compound with a dimmed
       text color and become hard to read — use full-strength text there,
       distinguished from the value below it by size/weight only, not color. */
    .tile-label { color: var(--primary-text-color); font-weight: 400; }
    .grid4 { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 8px; }
    .grid3 { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 10px; }
    .badge {
      font-size: 15px; padding: 4px 12px; border-radius: 12px;
      background: var(--success-color); color: white;
    }
    button.sa-btn {
      background: none; cursor: pointer; padding: 10px 4px; font-size: 14px;
      border: 1px solid var(--divider-color); border-radius: var(--ha-card-border-radius, 12px);
      color: var(--primary-text-color); display: flex; flex-direction: column;
      align-items: center; gap: 4px;
    }
    button.sa-btn.active { border-color: var(--primary-color); color: var(--primary-color); }
    button.sa-btn ha-icon { --mdc-icon-size: 20px; }
    ha-icon.lg { --mdc-icon-size: 24px; }
    button.sa-help-btn {
      all: unset; cursor: pointer; box-sizing: border-box;
      width: 16px; height: 16px; min-width: 16px; border-radius: 50%;
      border: 1px solid var(--secondary-text-color);
      color: var(--secondary-text-color); font-size: 11px; font-weight: 600;
      line-height: 14px; text-align: center; display: inline-flex;
      align-items: center; justify-content: center; opacity: 0.6; flex-shrink: 0;
    }
    button.sa-help-btn:hover { opacity: 1; border-color: var(--primary-color); color: var(--primary-color); }
  `;

  // -------------------------------------------------------------- base card

  class SolarAiBaseCard extends HTMLElement {
    constructor() {
      super();
      this._root = this.attachShadow({ mode: 'open' });
      this._lastSig = null;
    }

    setConfig(config) {
      if (!config) throw new Error('Invalid configuration');
      this._config = config;
    }

    set hass(hass) {
      this._hass = hass;
      try {
        const s = this._signature(hass);
        if (s === this._lastSig) return;
        this._lastSig = s;
        this._render();
        this._applyCardStyle();
      } catch (err) {
        console.error('Solar AI card render error (' + this.tagName + '):', err);
        this._root.innerHTML = `<ha-card style="padding:16px;color:var(--error-color);">
          <div style="font-weight:500;margin-bottom:4px;">${escapeHtml(this.tagName.toLowerCase())} render error</div>
          <div style="font-size:15px;font-family:monospace;white-space:pre-wrap;">${escapeHtml(err && err.stack ? err.stack : String(err))}</div>
        </ha-card>`;
      }
    }

    _watchedEntities() { return []; }
    _signature(hass) {
      // Include the card-style select so every card re-renders when it flips.
      const sid = cardStyleEntityId(hass);
      const styleState = sid && hass.states[sid] ? hass.states[sid].state : 'native';
      return sig(hass, this._watchedEntities()) + '|style:' + styleState;
    }

    // v1.14.0 — (re)inject the card-style CSS into this card's shadow root after
    // each render. _render() replaces innerHTML (wiping any prior style), so this
    // runs right after it. Native mode injects nothing.
    _applyCardStyle() {
      try {
        const css = cardStyleCss(getCardStyle(this._hass));
        let st = this._root.querySelector('#sai-style');
        if (!css) { if (st) st.remove(); return; }
        if (!st) {
          st = document.createElement('style');
          st.id = 'sai-style';
          this._root.appendChild(st);
        }
        st.textContent = css;
      } catch (e) { /* never let styling break a card */ }
    }

    getCardSize() { return 3; }
  }

  // --------------------------------------------------------- status (hero)

  class SolarAiStatusCard extends SolarAiBaseCard {
    _watchedEntities() {
      const c = this._config;
      return [
        c.mode_entity, c.mode_reason_entity, c.enabled_entity,
        c.house_load_entity, c.solar_entity,
        c.battery_charge_entity, c.battery_discharge_entity,
        c.battery_soc_entity, c.battery_floor_entity, c.battery_temp_entity,
        c.grid_import_entity, c.grid_export_entity,
        c.ev_power_entity, c.ev_status_entity, c.ev_connected_entity,
        c.buy_price_entity, c.sell_price_entity, c.savings_today_entity,
        c.solar_forecast_entity, c.solar_actual_today_entity,
      ];
    }

    getCardSize() { return 7; }

    // v1.13.8 — per-second countdown for the ARMING/COOLING banner. Ticks
    // between coordinator updates so the number visibly counts 30-29-28...
    connectedCallback() {
      if (this._tickTimer) return;
      this._tickTimer = setInterval(() => this._tickCountdown(), 1000);
    }
    disconnectedCallback() {
      if (this._tickTimer) {
        clearInterval(this._tickTimer);
        this._tickTimer = null;
      }
    }
    _tickCountdown() {
      const el = this._root && this._root.querySelector('span[data-countdown-until]');
      if (!el) return;
      const iso = el.getAttribute('data-countdown-until');
      const kind = el.getAttribute('data-countdown-kind');
      if (!iso || !kind || !this._hass) return;
      const deadline = Date.parse(iso);
      if (isNaN(deadline)) return;
      const remaining = Math.max(0, Math.round((deadline - Date.now()) / 1000));
      el.textContent = t(this._hass, kind, remaining);
    }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;

      const mode = state(hass, c.mode_entity) || '–';
      const modeReason = state(hass, c.mode_reason_entity) || '';
      const enabled = state(hass, c.enabled_entity) === 'on';

      const evPower = num(hass, c.ev_power_entity);
      const houseLoadRaw = num(hass, c.house_load_entity);
      const houseLoad = Math.max(houseLoadRaw - evPower, 0);

      const solar = num(hass, c.solar_entity);
      const batC = num(hass, c.battery_charge_entity);
      const batD = num(hass, c.battery_discharge_entity);
      const soc = num(hass, c.battery_soc_entity);
      const floor = num(hass, c.battery_floor_entity);
      // v1.19.0 — optional: cell temperature on the battery tile. Absent
      // config or an unavailable sensor simply leaves the line as it was.
      const batTemp = c.battery_temp_entity ? num(hass, c.battery_temp_entity) : null;
      const gridImp = num(hass, c.grid_import_entity);
      const gridExp = num(hass, c.grid_export_entity);

      const livePhases = attr(hass, c.ev_power_entity, 'live_phases', null);
      const targetPhases = attr(hass, c.ev_power_entity, 'target_phases', null);
      const phase = livePhases || targetPhases;

      // Plug-in state for the EV tile. Prefer the explicit ev_connected sensor;
      // if it isn't configured or is unknown, infer from live power / phase.
      const evConnRaw = c.ev_connected_entity ? state(hass, c.ev_connected_entity) : null;
      const evConnected = evConnRaw === 'on'
        ? true
        : (evConnRaw === 'off' ? false : (evPower > 0.05 || !!phase));

      const armingS = attr(hass, c.ev_status_entity, 'arming_seconds_left', 0) || 0;
      const coolingS = attr(hass, c.ev_status_entity, 'cooling_seconds_left', 0) || 0;
      // v1.13.8 — ISO deadlines for a per-second countdown ticked client-
      // side. The static *_seconds_left values refresh only on the
      // coordinator tick (~10-30 s), so without live subtraction the
      // banner jumps in coarse steps.
      const armingUntil = attr(hass, c.ev_status_entity, 'arming_until', null);
      const coolingUntil = attr(hass, c.ev_status_entity, 'cooling_until', null);
      const evReason = attr(hass, c.ev_status_entity, 'reason', '');

      const buyPrice = num(hass, c.buy_price_entity);
      const sellPrice = num(hass, c.sell_price_entity);
      const savedToday = num(hass, c.savings_today_entity);
      const priceCur = currency(hass, c.buy_price_entity);
      const savedCur = currency(hass, c.savings_today_entity);

      const todayRest = attr(hass, c.solar_forecast_entity, 'today_remaining_kwh', null);
      const tomorrow = attr(hass, c.solar_forecast_entity, 'tomorrow_kwh', null);
      const actualToday = num(hass, c.solar_actual_today_entity);

      // v1.13.8 — the banner span carries a data-countdown-until attribute
      // with the deadline ISO string and a data-countdown-kind marking
      // which translation key to use. _tickCountdown() picks it up and
      // rewrites the text every second between server updates.
      let banner = '';
      if (armingS > 0) {
        const iso = armingUntil ? String(armingUntil) : '';
        banner = `<div class="row" style="background:var(--warning-color);opacity:.85;border-radius:12px;padding:6px 12px;margin-bottom:12px;">
          <span style="font-size:15px;color:#000;" data-countdown-until="${iso}" data-countdown-kind="starting_in">${t(hass, 'starting_in', Math.round(armingS))}</span></div>`;
      } else if (coolingS > 0) {
        const iso = coolingUntil ? String(coolingUntil) : '';
        banner = `<div class="row" style="background:var(--warning-color);opacity:.85;border-radius:12px;padding:6px 12px;margin-bottom:12px;">
          <span style="font-size:15px;color:#000;" data-countdown-until="${iso}" data-countdown-kind="ev_stops_in">${t(hass, 'ev_stops_in', Math.round(coolingS))}</span></div>`;
      }

      const gridColor = gridExp > gridImp ? 'var(--success-color)' : (gridImp > 0.05 ? 'var(--error-color)' : 'var(--secondary-text-color)');
      const gridLabel = gridExp > gridImp ? t(hass, 'selling') : (gridImp > 0.05 ? t(hass, 'buying') : '');
      const gridVal = gridExp > gridImp ? gridExp : gridImp;

      // v1.10.3 — the battery tile showed a bare magnitude with no charge/
      // discharge indicator, unlike the grid tile right next to it (which
      // has always had an explicit "Buying"/"Selling" label). A user misread
      // "1.5 kW" as the battery helping cover load, when it was actually
      // charging — taking a share of the solar for itself — which made an
      // entirely normal small grid trickle look like a bug. Mirrors the grid
      // tile's own label+color pattern so the direction is never ambiguous.
      const batColor = batC > 0.05 ? 'var(--primary-color)' : (batD > 0.05 ? 'var(--success-color)' : 'var(--secondary-text-color)');
      const batLabel = batC > 0.05 ? t(hass, 'battery_charging') : (batD > 0.05 ? t(hass, 'battery_discharging') : '');
      const batVal = batC > 0.05 ? batC : batD;

      let forecastRow = '';
      if (todayRest !== null || tomorrow !== null) {
        forecastRow = `<div class="row tile" style="margin-bottom:12px;">
          <div>
            <div class="tile-label" style="font-size:15px;">${t(hass, 'solar_today')}</div>
            <div style="font-size:17px;font-weight:500;">${fmt(actualToday, 1)} + ${fmt(todayRest, 1)} = ${fmt(actualToday + (todayRest || 0), 1)} kWh</div>
          </div>
          <div style="text-align:right;">
            <div class="tile-label" style="font-size:15px;">${t(hass, 'tomorrow')}</div>
            <div style="font-size:17px;font-weight:500;">${fmt(tomorrow, 1)} kWh</div>
          </div>
        </div>`;
      }

      this._root.innerHTML = `
        <style>${BASE_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          <div class="row" style="margin-bottom:12px;" data-action="mode-info">
            <div class="row" style="gap:8px;">
              <ha-icon icon="mdi:solar-power-variant" class="lg" style="color:var(--warning-color);"></ha-icon>
              <span style="font-size:19px;font-weight:500;">Solar AI</span>
            </div>
            <span class="badge" data-action="toggle-enabled" style="cursor:pointer;background:${enabled ? 'var(--success-color)' : 'var(--disabled-text-color)'};">${escapeHtml(mode)}</span>
          </div>

          ${banner}

          <div style="text-align:center;margin-bottom:12px;">
            <div class="tile-label" style="font-size:16px;">${t(hass, 'house_load')}</div>
            <div style="font-size:32px;font-weight:500;">${fmt(houseLoad, 1)} kW</div>
          </div>

          <div class="grid4" style="margin-bottom:12px;">
            <div class="tile" data-action="more-info" data-entity="${c.solar_entity || ''}">
              <ha-icon icon="mdi:weather-sunny" style="color:var(--warning-color);"></ha-icon>
              <div class="tile-label" style="font-size:14px;margin-top:4px;">${t(hass, 'solar')}</div>
              <div style="font-size:19px;font-weight:500;">${fmt(solar, 1)} kW</div>
            </div>
            <div class="tile" data-action="more-info" data-entity="${c.battery_soc_entity || ''}">
              <ha-icon icon="mdi:battery-high" style="color:var(--primary-color);"></ha-icon>
              <div class="tile-label" style="font-size:14px;margin-top:4px;">${t(hass, 'battery')}</div>
              <div style="font-size:19px;font-weight:500;color:${batColor};">${fmt(batVal, 1)} kW</div>
              <div style="font-size:13px;margin-top:1px;color:${batColor};">${batLabel}</div>
              <div style="position:relative;height:5px;background:var(--divider-color);border-radius:3px;margin-top:6px;">
                <div style="position:absolute;left:0;top:0;height:100%;width:${Math.min(100, Math.max(0, soc))}%;background:var(--primary-color);border-radius:3px;"></div>
                <div style="position:absolute;left:${Math.min(100, Math.max(0, floor))}%;top:-2px;width:1.5px;height:9px;background:var(--secondary-text-color);"></div>
              </div>
              <div class="tile-label" style="font-size:13px;margin-top:3px;">${Math.round(soc)}% &middot; ${t(hass, 'floor')} ${Math.round(floor)}%${
                Number.isFinite(batTemp) ? ` &middot; ${fmt(batTemp, 1)}&deg;C` : ''}</div>
            </div>
            <div class="tile" data-action="more-info" data-entity="${c.grid_import_entity || ''}">
              <ha-icon icon="mdi:transmission-tower" style="color:var(--info-color, #039be5);"></ha-icon>
              <div class="tile-label" style="font-size:14px;margin-top:4px;">${t(hass, 'grid')}</div>
              <div style="font-size:19px;font-weight:500;color:${gridColor};">${fmt(gridVal, 1)} kW</div>
              <div style="font-size:13px;margin-top:3px;color:${gridColor};">${gridLabel}</div>
            </div>
            <div class="tile" data-action="more-info" data-entity="${(c.ev_connected_entity || c.ev_power_entity) || ''}">
              <ha-icon icon="${evConnected ? 'mdi:car-electric' : 'mdi:power-plug-off'}" style="color:${evConnected ? 'var(--success-color, #43a047)' : 'var(--secondary-text-color, #8a8a8a)'};"></ha-icon>
              <div class="tile-label" style="font-size:14px;margin-top:4px;">${t(hass, 'ev')}</div>
              ${evConnected
                ? `<div style="font-size:19px;font-weight:500;">${fmt(evPower, 1)} kW</div>
              <div style="font-size:13px;margin-top:3px;color:var(--success-color, #43a047);">${phase ? `${phase}&phi; &middot; ` : ''}${t(hass, 'ev_connected_label')}</div>`
                : `<div style="font-size:16px;font-weight:500;color:var(--secondary-text-color, #8a8a8a);margin-top:6px;">${t(hass, 'ev_disconnected_label')}</div>`}
            </div>
          </div>

          <div class="grid3" style="margin-bottom:12px;">
            <div class="tile" data-action="navigate" data-path="${c.prices_navigate_path || ''}">
              <div class="tile-label" style="font-size:15px;">${t(hass, 'buy_now')}</div>
              <div style="font-size:22px;font-weight:500;">${fmt(buyPrice, 2)} ${priceCur}</div>
            </div>
            <div class="tile" data-action="navigate" data-path="${c.prices_navigate_path || ''}">
              <div class="tile-label" style="font-size:15px;">${t(hass, 'sell_now')}</div>
              <div style="font-size:22px;font-weight:500;">${fmt(sellPrice, 2)} ${priceCur}</div>
            </div>
            <div class="tile" data-action="more-info" data-entity="${c.savings_today_entity || ''}">
              <div class="tile-label" style="font-size:15px;">${t(hass, 'saved_today')}</div>
              <div style="font-size:22px;font-weight:500;color:var(--success-color);">${fmt(savedToday, 0)} ${savedCur}</div>
            </div>
          </div>

          ${forecastRow}

          <div style="border-top:1px solid var(--divider-color);padding-top:8px;">
            ${modeReason ? `<div class="muted" style="font-size:15px;">${escapeHtml(modeReason)}</div>` : ''}
            ${evReason ? `<div class="muted" style="font-size:15px;">EV: ${escapeHtml(evReason)}</div>` : ''}
          </div>
        </div>
        </ha-card>
      `;

      this._bindClicks(c);
    }

    _bindClicks(c) {
      if (this._bound) return;
      this._bound = true;
      this._root.addEventListener('click', (ev) => {
        const target = ev.composedPath().find((n) => n && n.dataset && n.dataset.action);
        if (!target) return;
        const action = target.dataset.action;
        if (action === 'toggle-enabled' && c.enabled_entity) {
          const domain = c.enabled_entity.split('.')[0];
          callService(this._hass, domain, 'toggle', { entity_id: c.enabled_entity });
        } else if (action === 'mode-info' && c.mode_entity) {
          moreInfo(this, c.mode_entity);
        } else if (action === 'more-info' && target.dataset.entity) {
          moreInfo(this, target.dataset.entity);
        } else if (action === 'navigate' && target.dataset.path) {
          navigate(target.dataset.path);
        }
      });
    }
  }
  try {
    customElements.define('solar-ai-status-card', SolarAiStatusCard);
    console.info('Solar AI: registered <solar-ai-status-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-status-card>', err);
  }

  // ------------------------------------------------------------ mode picker

  const MODE_ICONS = {
    locked: 'mdi:lock', pv: 'mdi:weather-sunny', pv_battery: 'mdi:weather-sunny-alert',
    full: 'mdi:rocket-launch', scheduled: 'mdi:calendar-clock',
  };
  const MODE_ICON_COLORS = {
    locked: 'var(--secondary-text-color)', pv: 'var(--warning-color)',
    pv_battery: 'var(--primary-color)', full: 'var(--error-color)',
    scheduled: '#9c27b0',
  };
  const MODE_LABELS = {
    en: { locked: 'Locked', pv: 'Solar', pv_battery: 'Solar+Bat', full: 'Fast', scheduled: 'Scheduled' },
    da: { locked: 'Fra', pv: 'Sol', pv_battery: 'Sol+Bat', full: 'Hurtig', scheduled: 'Planlagt' },
  };

  class SolarAiModePickerCard extends SolarAiBaseCard {
    _watchedEntities() { return [this._config.entity]; }
    getCardSize() { return 2; }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass || !c.entity) return;
      const st = hass.states[c.entity];
      const options = (st && st.attributes && st.attributes.options) || [];
      const current = st ? st.state : null;
      const lang = (hass.language || 'en').slice(0, 2);
      const labels = MODE_LABELS[lang] || MODE_LABELS.en;

      const buttons = options.map((opt) => {
        const icon = MODE_ICONS[opt] || 'mdi:radiobox-blank';
        const iconColor = MODE_ICON_COLORS[opt] || 'var(--primary-text-color)';
        const label = labels[opt] || (opt.charAt(0).toUpperCase() + opt.slice(1));
        const active = opt === current;
        return `<button class="sa-btn${active ? ' active' : ''}" data-option="${escapeHtml(opt)}">
          <ha-icon icon="${icon}" style="color:${iconColor};"></ha-icon><span>${escapeHtml(label)}</span></button>`;
      }).join('');

      this._root.innerHTML = `
        <style>${BASE_CSS}
          .picker { display: grid; grid-template-columns: repeat(${Math.max(options.length, 1)}, minmax(0,1fr)); gap: 6px; }
        </style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div style="font-size:16px;color:var(--secondary-text-color);margin-bottom:8px;">${escapeHtml(c.title)}</div>` : ''}
          <div class="picker">${buttons}</div>
        </div>
        </ha-card>
      `;

      this._root.querySelectorAll('button[data-option]').forEach((btn) => {
        btn.addEventListener('click', () => {
          callService(hass, 'select', 'select_option', {
            entity_id: c.entity, option: btn.dataset.option,
          });
        });
      });
    }
  }
  try {
    customElements.define('solar-ai-mode-picker-card', SolarAiModePickerCard);
    console.info('Solar AI: registered <solar-ai-mode-picker-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-mode-picker-card>', err);
  }

  // ------------------------------------------------------- charge button

  // v1.19.1 — one button for both halves of a manual grid charge. A core
  // `button` card can only fire one fixed action, so start and stop needed two
  // of them; this reads the operating-mode sensor and calls whichever service
  // applies. `restore_normal` is not charge-specific — it ends an export
  // session too — so while the battery is exporting the button says so and
  // does nothing rather than quietly cancelling the sale.
  class SolarAiChargeButtonCard extends SolarAiBaseCard {
    _watchedEntities() { return [this._config.mode_entity]; }
    getCardSize() { return 2; }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass || !c.mode_entity) return;
      const st = hass.states[c.mode_entity];
      const mode = st ? st.state : null;
      const charging = mode === 'grid_charging';
      const exporting = mode === 'exporting';

      const label = charging ? t(hass, 'charge_stop') : t(hass, 'charge_start');
      const sub = exporting
        ? t(hass, 'charge_busy')
        : (charging ? t(hass, 'charge_running') : t(hass, 'charge_idle'));
      const icon = charging ? 'mdi:stop-circle-outline' : 'mdi:battery-charging-high';
      const color = charging
        ? 'var(--error-color, #db4437)'
        : 'var(--primary-color)';

      this._root.innerHTML = `
        <style>${BASE_CSS}
          .chg { display:flex; align-items:center; gap:14px; width:100%;
                 background:none; border:none; cursor:pointer; padding:4px 2px;
                 font-family:inherit; text-align:left; color:var(--primary-text-color); }
          .chg[disabled] { cursor:default; opacity:.55; }
          .chg ha-icon { --mdc-icon-size:34px; flex:0 0 auto; }
          .chg .lbl { font-size:17px; font-weight:500; }
          .chg .sub { font-size:14px; color:var(--secondary-text-color); margin-top:2px; }
        </style>
        <ha-card>
        <div class="sa-inner">
          <button class="chg" ${exporting ? 'disabled' : ''}>
            <ha-icon icon="${icon}" style="color:${color};"></ha-icon>
            <span>
              <div class="lbl">${escapeHtml(label)}</div>
              <div class="sub">${escapeHtml(sub)}</div>
            </span>
          </button>
        </div>
        </ha-card>
      `;

      const btn = this._root.querySelector('button.chg');
      if (btn && !exporting) {
        btn.addEventListener('click', () => {
          callService(hass, 'battery_arbitrage',
            charging ? 'restore_normal' : 'force_grid_charge', {});
        });
      }
    }
  }
  try {
    customElements.define('solar-ai-charge-button-card', SolarAiChargeButtonCard);
    console.info('Solar AI: registered <solar-ai-charge-button-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-charge-button-card>', err);
  }

  // -------------------------------------------------------------- nav card

  // v1.14.0 — the four key accents resolve to the control-room palette via the
  // `--sai-accent-*` custom properties SolarAiBaseCard sets on :host in ROUNDED
  // mode (and, since v1.33.0, to each built-in theme's accents); the var() fallback is the original Material colour, so NATIVE mode is
  // unchanged. Purple carries the schedule accent (SCHED_ACCENT below). No JS
  // mode-threading needed — the cascade inside each card's shadow root does it.
  const NAMED_COLORS = {
    red: '#e51c23', pink: '#e91e63',
    purple: 'var(--sai-accent-violet, #9c27b0)', 'deep-purple': '#673ab7',
    blue: 'var(--sai-accent-blue, #2196f3)', 'light-blue': '#03a9f4',
    cyan: '#00bcd4', teal: '#009688',
    green: 'var(--sai-accent-green, var(--success-color))',
    amber: 'var(--sai-accent-amber, var(--warning-color))', orange: '#ff9800',
    'blue-grey': '#607d8b', grey: 'var(--secondary-text-color)', brown: '#795548',
  };

  class SolarAiNavCard extends SolarAiBaseCard {
    _watchedEntities() { return []; }
    getCardSize() { return 1; }

    _render() {
      const c = this._config;
      const items = c.items || [];
      const buttons = items.map((item) => {
        const color = NAMED_COLORS[item.icon_color] || item.icon_color || 'var(--primary-text-color)';
        return `
        <button class="sa-btn" data-path="${escapeHtml(item.path || '')}">
          <ha-icon icon="${escapeHtml(item.icon || 'mdi:link')}" style="color:${color};"></ha-icon>
          <span>${escapeHtml(item.label || '')}</span>
        </button>`;
      }).join('');

      this._root.innerHTML = `
        <style>${BASE_CSS}
          .nav { display: grid; grid-template-columns: repeat(${Math.max(items.length, 1)}, minmax(0,1fr)); gap: 6px; }
        </style>
        <ha-card>
        <div class="sa-inner">
          <div class="nav">${buttons}</div>
        </div>
        </ha-card>
      `;

      this._root.querySelectorAll('button[data-path]').forEach((btn) => {
        btn.addEventListener('click', () => navigate(btn.dataset.path));
      });
    }
  }
  try {
    customElements.define('solar-ai-nav-card', SolarAiNavCard);
    console.info('Solar AI: registered <solar-ai-nav-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-nav-card>', err);
  }

  // ---------------------------------------------------------- chart engine

  const TIER_COLORS = ['var(--success-color)', 'var(--warning-color)', 'var(--warning-color)', 'var(--error-color)'];
  const TIER_TEXT_COLORS = ['white', 'black', 'black', 'white'];

  function seriesPoints(hass, s) {
    const raw = attr(hass, s.entity, s.path || 'slots', []) || [];
    return raw.map((item) => {
      let x;
      if (s.x === 'h') {
        x = (item.h || 0) + (item.m || 0) / 60;
      } else if (item[s.x] && typeof item[s.x] === 'string' && item[s.x].length > 10 && item[s.x].indexOf('T') > -1) {
        x = new Date(item[s.x]).getTime();
      } else {
        x = item[s.x];
      }
      return { x, y: item[s.y], raw: item };
    }).filter((p) => p.y !== null && p.y !== undefined && Number.isFinite(p.y));
  }

  function renderChartSvg(cfg, allSeries, width, height) {
    const padL = 40, padR = 8, padT = 8, padB = 22;
    const plotW = Math.max(10, width - padL - padR);
    const plotH = Math.max(10, height - padT - padB);

    const isCategory = cfg.x_type === 'category';
    let allX = [];
    allSeries.forEach((s) => s.points.forEach((p) => allX.push(p.x)));
    let xMin, xMax, catList = [];
    if (cfg.x_type === 'hour_offset') {
      xMin = 0; xMax = 24;
    } else if (isCategory) {
      catList = Array.from(new Set(allX)).sort();
      xMin = 0; xMax = Math.max(1, catList.length - 1);
    } else {
      xMin = Math.min(...allX); xMax = Math.max(...allX);
      if (!Number.isFinite(xMin) || !Number.isFinite(xMax) || xMin === xMax) { xMin = 0; xMax = 1; }
    }

    let yMin = 0, yMax = 1;
    const allY = [];
    allSeries.forEach((s) => s.points.forEach((p) => allY.push(p.y)));
    if (allY.length) {
      yMin = Math.min(0, ...allY);
      yMax = Math.max(...allY) * 1.15 || 1;
    }
    if (yMax === yMin) yMax = yMin + 1;

    function xPos(x) {
      const xi = isCategory ? catList.indexOf(x) : x;
      return padL + ((xi - xMin) / (xMax - xMin)) * plotW;
    }
    function yPos(y) {
      return padT + plotH - ((y - yMin) / (yMax - yMin)) * plotH;
    }

    let svg = '';
    const gridN = 4;
    for (let i = 0; i <= gridN; i++) {
      const yVal = yMin + (yMax - yMin) * (i / gridN);
      const yy = yPos(yVal);
      svg += `<line x1="${padL}" y1="${yy}" x2="${padL + plotW}" y2="${yy}" stroke="var(--divider-color)" stroke-width="0.5"/>`;
      svg += `<text x="${padL - 6}" y="${yy + 3}" text-anchor="end" font-size="12" fill="var(--secondary-text-color)">${yVal.toFixed(cfg.unit === 'kW' ? 1 : (Math.abs(yVal) < 10 ? 2 : 0))}</text>`;
    }

    const barSeries = allSeries.filter((s) => s.type === 'bar');
    const nBars = Math.max(1, barSeries.length);
    barSeries.forEach((s, si) => {
      const n = s.points.length || 1;
      const stepPx = plotW / (isCategory ? Math.max(catList.length, 1) : (cfg.x_type === 'hour_offset' ? 24 : n));
      const barW = Math.max(1, (stepPx * 0.7) / nBars);
      s.points.forEach((p) => {
        const cx = xPos(p.x);
        const bx = cx - (stepPx * 0.35) + si * barW;
        const by = yPos(Math.max(p.y, 0));
        const h2 = Math.abs(yPos(p.y) - yPos(0));
        const color = s.tierThresholds ? tierColor(p.y, s.tierThresholds, s.invert) : s.color;
        svg += `<rect x="${bx}" y="${Math.min(by, yPos(0))}" width="${barW}" height="${Math.max(1, h2)}" fill="${color}" rx="1.5">
          <title>${escapeHtml(s.name)}: ${fmt(p.y, 2)}</title></rect>`;
      });
    });

    allSeries.filter((s) => s.type === 'line').forEach((s) => {
      if (!s.points.length) return;
      const pts = s.points.slice().sort((a, b) => (isCategory ? catList.indexOf(a.x) - catList.indexOf(b.x) : a.x - b.x));
      let d = '';
      pts.forEach((p, i) => {
        const px = xPos(p.x), py = yPos(p.y);
        if (i === 0) { d += `M ${px},${py}`; return; }
        if (s.curve === 'step') {
          const prev = pts[i - 1];
          const prevX = xPos(prev.x);
          d += ` L ${prevX},${py} L ${px},${py}`;
        } else {
          d += ` L ${px},${py}`;
        }
      });
      svg += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2"/>`;
      pts.forEach((p) => {
        svg += `<circle cx="${xPos(p.x)}" cy="${yPos(p.y)}" r="1.6" fill="${s.color}"><title>${escapeHtml(s.name)}: ${fmt(p.y, 2)}</title></circle>`;
      });
    });

    if (cfg.now_marker && cfg.x_type !== 'category') {
      const nowX = cfg.x_type === 'hour_offset'
        ? (new Date().getHours() + new Date().getMinutes() / 60)
        : Date.now();
      if (nowX >= xMin && nowX <= xMax) {
        const nx = xPos(nowX);
        svg += `<line x1="${nx}" y1="${padT}" x2="${nx}" y2="${padT + plotH}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="3,2"/>`;
      }
    }

    const xTickCount = Math.min(8, isCategory ? catList.length : 8);
    for (let i = 0; i <= xTickCount; i++) {
      const frac = i / xTickCount;
      const xv = isCategory ? catList[Math.round(frac * (catList.length - 1))] : xMin + (xMax - xMin) * frac;
      if (xv === undefined) continue;
      const xx = xPos(xv);
      let label;
      if (cfg.x_type === 'hour_offset') label = String(Math.round(xv)).padStart(2, '0');
      else if (isCategory) label = String(xv).slice(5);
      else label = new Date(xv).toLocaleTimeString([], { hour: '2-digit' });
      svg += `<text x="${xx}" y="${height - 6}" text-anchor="middle" font-size="12" fill="var(--secondary-text-color)">${label}</text>`;
    }

    return `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid meet" style="display:block;width:100%;height:${height}px;">${svg}</svg>`;
  }

  function tierIndex(v, thresholds, invert) {
    let tier = thresholds.length;
    for (let i = 0; i < thresholds.length; i++) {
      if (v < thresholds[i]) { tier = i; break; }
    }
    if (invert) tier = thresholds.length - tier;
    return Math.min(tier, TIER_COLORS.length - 1);
  }
  function tierColor(v, thresholds, invert) {
    return TIER_COLORS[tierIndex(v, thresholds, invert)];
  }
  function tierTextColor(v, thresholds, invert) {
    return TIER_TEXT_COLORS[tierIndex(v, thresholds, invert)];
  }

  class SolarAiChartCard extends SolarAiBaseCard {
    _watchedEntities() { return (this._config.series || []).map((s) => s.entity); }
    getCardSize() { return 4; }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const height = c.height || 220;

      const allSeries = (c.series || []).map((s) => ({
        ...s,
        points: seriesPoints(hass, { ...s, x: c.x_type === 'category' ? s.x : (c.x_type === 'hour_offset' ? 'h' : s.x) }),
      }));

      const svg = renderChartSvg(c, allSeries, 640, height);
      const legend = allSeries.map((s) => `
        <span style="font-size:14px;color:var(--secondary-text-color);display:inline-flex;align-items:center;gap:4px;margin-right:14px;">
          <span style="width:8px;height:8px;border-radius:2px;background:${s.color};display:inline-block;"></span>${escapeHtml(s.name || s.entity)}
        </span>`).join('');

      this._root.innerHTML = `
        <style>${BASE_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div style="font-size:17px;font-weight:500;margin-bottom:8px;display:flex;align-items:center;gap:8px;">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-text-color)'};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : ''}
          <div style="position:relative;">${svg}</div>
          <div style="text-align:center;margin-top:6px;">${legend}</div>
        </div>
        </ha-card>
      `;
    }
  }
  try {
    customElements.define('solar-ai-chart-card', SolarAiChartCard);
    console.info('Solar AI: registered <solar-ai-chart-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-chart-card>', err);
  }

  // ------------------------------------------------------------- hour grid

  class SolarAiGridCard extends SolarAiBaseCard {
    _watchedEntities() {
      const c = this._config;
      return [c.entity, c.charge_entity, c.export_entity].filter(Boolean);
    }
    getCardSize() { return 3; }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const mode = c.mode || 'toggle';
      const nowHour = new Date().getHours();

      let cells = [];
      if (mode === 'toggle') {
        const blocked = (state(hass, c.entity) || '').split(',').map((s) => s.trim()).filter(Boolean);
        cells = Array.from({ length: 24 }, (_, h) => {
          const isBlocked = blocked.includes(String(h));
          return {
            label: String(h).padStart(2, '0'),
            bg: isBlocked ? 'var(--error-color)' : 'var(--secondary-background-color, rgba(127,127,127,0.08))',
            color: isBlocked ? 'white' : 'var(--secondary-text-color)',
            action: 'toggle', hour: h, blocked: isBlocked,
          };
        });
      } else if (mode === 'heatmap') {
        const raw = attr(hass, c.entity, c.path || 'slots', []) || [];
        const today = new Date(); today.setHours(0, 0, 0, 0);
        const tomorrow = new Date(today.getTime() + 86400000);
        const dayKey = (d) => d.toISOString().slice(0, 10);
        const byDay = { [dayKey(today)]: {}, [dayKey(tomorrow)]: {} };
        raw.forEach((item) => {
          const d = new Date(item[c.x_field || 'iso']);
          const key = dayKey(new Date(d.getFullYear(), d.getMonth(), d.getDate()));
          if (byDay[key]) byDay[key][d.getHours()] = item[c.value_field];
        });
        const thresholds = c.thresholds || [1.0, 1.5, 2.0];
        // Header row of hour labels — without this there's no way to tell
        // which column is which hour; the original markdown table had this
        // as its header row, the grid dropped it entirely.
        for (let h = 0; h < 24; h++) {
          cells.push({
            label: String(h).padStart(2, '0'), bg: 'transparent',
            color: 'var(--secondary-text-color)', outline: h === nowHour,
          });
        }
        [dayKey(today), dayKey(tomorrow)].forEach((key, rowIdx) => {
          for (let h = 0; h < 24; h++) {
            const v = byDay[key][h];
            const isNow = rowIdx === 0 && h === nowHour;
            cells.push({
              label: v === undefined ? '·' : v.toFixed(2),
              bg: v === undefined ? 'transparent' : tierColor(v, thresholds, c.invert),
              color: v === undefined ? 'var(--secondary-text-color)' : tierTextColor(v, thresholds, c.invert),
              outline: isNow,
            });
          }
        });
      } else if (mode === 'timeline') {
        const chargeHrs = attr(hass, c.entity, c.charge_field || 'charge_hours_today', []) || [];
        const exportHrs = attr(hass, c.entity, c.export_field || 'export_hours_today', []) || [];
        cells = Array.from({ length: 24 }, (_, h) => {
          const isNow = h === nowHour;
          if (chargeHrs.includes(h)) return { label: '⚡', bg: 'var(--warning-color)', color: '#000', outline: isNow };
          if (exportHrs.includes(h)) return { label: '$', bg: 'var(--success-color)', color: 'white', outline: isNow };
          return { label: String(h).padStart(2, '0'), bg: 'transparent', color: 'var(--secondary-text-color)', outline: isNow };
        });
      }

      const cols = mode === 'toggle' ? 12 : 24;
      const cellMin = mode === 'toggle' ? 40 : 46;
      const cellsHtml = cells.map((cell) => `
        <div class="sa-cell" data-hour="${cell.hour !== undefined ? cell.hour : ''}"
             data-blocked="${cell.blocked ? '1' : '0'}"
             title="${escapeHtml(cell.label)}"
             style="aspect-ratio:1;border-radius:4px;background:${cell.bg};color:${cell.color};
                    display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:500;cursor:${mode === 'toggle' ? 'pointer' : 'default'};
                    ${cell.outline ? 'outline:2px solid var(--primary-color);outline-offset:-1px;' : ''}">${cell.label}</div>
      `).join('');

      this._root.innerHTML = `
        <style>${BASE_CSS}
          .sa-grid-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; padding-bottom: 4px; }
          .sa-grid { display: grid; grid-template-columns: repeat(${cols}, minmax(${cellMin}px, 1fr)); gap: 4px; }
        </style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div style="font-size:17px;font-weight:500;margin-bottom:2px;display:flex;align-items:center;gap:8px;">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-text-color)'};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : ''}
          ${c.subtitle ? `<div class="muted" style="font-size:15px;margin-bottom:8px;">${escapeHtml(c.subtitle)}</div>` : ''}
          <div class="sa-grid-wrap"><div class="sa-grid">${cellsHtml}</div></div>
        </div>
        </ha-card>
      `;

      if (mode === 'toggle') {
        this._root.querySelectorAll('.sa-cell').forEach((cell) => {
          cell.addEventListener('click', () => {
            // Toggling calls a service and waits for the round-trip (service
            // call -> coordinator -> new hass -> re-render) before the cell's
            // color actually updates. With no immediate feedback, a second
            // tap during that gap silently un-does the first one — it looks
            // "random" but was really just two real toggles. Flip the cell's
            // own look right away (optimistic update) and briefly ignore
            // further clicks on it so a fast double-tap can't cancel itself.
            if (cell.dataset.pending === '1') return;
            cell.dataset.pending = '1';
            cell.style.pointerEvents = 'none';
            const nowBlocked = cell.dataset.blocked !== '1';
            cell.dataset.blocked = nowBlocked ? '1' : '0';
            cell.style.background = nowBlocked ? 'var(--error-color)' : 'var(--secondary-background-color, rgba(127,127,127,0.08))';
            cell.style.color = nowBlocked ? 'white' : 'var(--secondary-text-color)';
            const [domain, service] = (c.toggle_service || 'battery_arbitrage.toggle_blocked_sell_hour').split('.');
            callService(hass, domain, service, { hour: parseInt(cell.dataset.hour, 10) });
            setTimeout(() => { cell.style.pointerEvents = ''; delete cell.dataset.pending; }, 1200);
          });
        });
      }
    }
  }
  try {
    customElements.define('solar-ai-grid-card', SolarAiGridCard);
    console.info('Solar AI: registered <solar-ai-grid-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-grid-card>', err);
  }

  // ------------------------------------------------------------ price card
  //
  // v1.34.0 — buy/sell prices for the next 24 hours as bars, with the current,
  // cheapest and highest price on top and the planned buy and sell hours
  // marked under the bars. Pressing a bar shows that hour's prices in the
  // first box; pressing it again (or the current hour) goes back to now.

  const PRICE_L10N = {
    en: {
      buy: 'Buy', sell: 'Sell', now: 'Now', cheapest: 'Cheapest', priciest: 'Highest',
      today: 'Today', tomorrow: 'Tomorrow', tomorrow_lc: 'tomorrow', at: 'at ',
      axis_now: 'now', plan_buy: 'Planned buy', plan_sell: 'Planned sale',
      hint: 'Press a bar to see the price for that hour.',
      hint_picked: 'Press the bar again to go back to now.',
      no_prices: 'No price data yet.',
    },
    da: {
      buy: 'Køb', sell: 'Salg', now: 'Nu', cheapest: 'Billigst', priciest: 'Dyrest',
      today: 'I dag', tomorrow: 'I morgen', tomorrow_lc: 'i morgen', at: 'kl. ',
      axis_now: 'nu', plan_buy: 'Planlagt køb', plan_sell: 'Planlagt salg',
      hint: 'Tryk på en søjle for at se prisen for den time.',
      hint_picked: 'Tryk på søjlen igen for at vende tilbage til nu.',
      no_prices: 'Ingen prisdata endnu.',
    },
  };
  function pt(hass, key) {
    const lang = hass && hass.language ? hass.language.slice(0, 2) : 'en';
    const table = PRICE_L10N[lang] || PRICE_L10N.en;
    return key in table ? table[key] : PRICE_L10N.en[key];
  }

  // Hourly averages of the forecast slots for the 24 hours starting at the
  // current local hour. Each bar: {key, start, dayOffset, hour, buy, sell}.
  function priceBars(slots, now, xField) {
    const startNow = new Date(now); startNow.setMinutes(0, 0, 0);
    const midnight = new Date(now); midnight.setHours(0, 0, 0, 0);
    const groups = new Map();
    (slots || []).forEach((s) => {
      const d = new Date(s[xField]);
      const buy = Number(s.buy);
      const sell = Number(s.sell);
      if (isNaN(d.getTime()) || !Number.isFinite(buy) || !Number.isFinite(sell)) return;
      const h = new Date(d); h.setMinutes(0, 0, 0);
      if (h < startNow) return;
      const key = h.getTime();
      const g = groups.get(key) || { start: h, buy: 0, sell: 0, n: 0 };
      g.buy += buy; g.sell += sell; g.n += 1;
      groups.set(key, g);
    });
    return [...groups.keys()].sort((a, b) => a - b).slice(0, 24).map((key) => {
      const g = groups.get(key);
      const dayStart = new Date(g.start); dayStart.setHours(0, 0, 0, 0);
      return {
        key: String(key), start: g.start, hour: g.start.getHours(),
        dayOffset: Math.round((dayStart - midnight) / 86400000),
        buy: g.buy / g.n, sell: g.sell / g.n,
      };
    });
  }

  class SolarAiPriceCard extends SolarAiBaseCard {
    constructor() {
      super();
      this._side = null;
      this._pick = null;
    }

    // entity and plan_entity are optional: without them, or when the given id
    // does not exist, the card uses Solar AI's price forecast and plan sensors.
    static getStubConfig() { return {}; }

    setConfig(config) {
      super.setConfig(config);
      this._idsFor = null;
    }

    // Resolved once per registry and states snapshot that changes the answer.
    _ids() {
      const c = this._config;
      const hass = this._hass;
      const key = hass ? [hass.entities, !!(c.entity && hass.states[c.entity]),
        !!(c.plan_entity && hass.states[c.plan_entity])] : null;
      const f = this._idsFor;
      if (!f || !key || f.key[0] !== key[0] || f.key[1] !== key[1] || f.key[2] !== key[2]) {
        this._idsFor = {
          key: key || [],
          entity: resolveEntityId(hass, c.entity, 'sensor', 'price_forecast'),
          plan: resolveEntityId(hass, c.plan_entity, 'sensor', 'todays_plan'),
        };
      }
      return this._idsFor;
    }

    _watchedEntities() {
      const ids = this._ids();
      return [ids.entity, ids.plan].filter(Boolean);
    }
    // The bars start at the current hour, so a new hour must redraw even when
    // no entity changed.
    _signature(hass) { return super._signature(hass) + '|h:' + new Date().getHours(); }
    getCardSize() { return 5; }

    _redraw() {
      try { this._render(); this._applyCardStyle(); } catch (err) {
        console.error('Solar AI card render error (' + this.tagName + '):', err);
      }
    }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const side = this._side || (c.side === 'sell' ? 'sell' : 'buy');
      const other = side === 'buy' ? 'sell' : 'buy';
      const ids = this._ids();
      const unit = currency(hass, ids.entity) || 'DKK';
      const bars = priceBars(attr(hass, ids.entity, c.path || 'slots', []), new Date(), c.x_field || 'iso');
      if (this._pick && !bars.some((b) => b.key === this._pick)) this._pick = null;

      const plan = ids.plan;
      const hoursOf = (k) => new Set((attr(hass, plan, k, []) || []).map(Number));
      const planBuy = [hoursOf('charge_hours_today'), hoursOf('charge_hours_tomorrow')];
      const planSell = [hoursOf('export_hours_today'), hoursOf('export_hours_tomorrow')];
      const markOf = (b) => {
        if (!plan || b.dayOffset < 0 || b.dayOffset > 1) return null;
        if (planBuy[b.dayOffset].has(b.hour)) return 'buy';
        if (planSell[b.dayOffset].has(b.hour)) return 'sell';
        return null;
      };

      const hh = (h) => String(h).padStart(2, '0');
      const range = (b) => `${hh(b.hour)}–${hh((b.hour + 1) % 24)}`;
      const dayWord = (b) => (b.dayOffset === 0 ? pt(hass, 'today') : pt(hass, 'tomorrow'));
      const atWord = (b) => `${b.dayOffset > 0 ? pt(hass, 'tomorrow_lc') + ' ' : ''}${pt(hass, 'at')}${hh(b.hour)}`;
      const sideBtn = (s) => `<button class="sa-side${s === side ? ' on' : ''}" data-side="${s}">${escapeHtml(pt(hass, s))}</button>`;

      const head = `
        <div class="sa-head">
          ${c.title ? `<div class="sa-title">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-text-color)'};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : '<div></div>'}
          <div class="sa-sides">${sideBtn('buy')}${sideBtn('sell')}</div>
        </div>`;

      if (!bars.length) {
        this._root.innerHTML = `<style>${BASE_CSS}${PRICE_CSS}</style><ha-card><div class="sa-inner">${head}
          <div class="muted" style="font-size:15px;padding:12px 0;">${escapeHtml(pt(hass, 'no_prices'))}</div></div></ha-card>`;
        this._bindSides();
        return;
      }

      const vals = bars.map((b) => b[side]);
      const mx = Math.max(...vals);
      const mn = Math.min(...vals);
      const iMin = vals.indexOf(mn);
      const iMax = vals.indexOf(mx);
      const lo = mn >= 0 ? mn * 0.85 : mn * 1.15;
      const span = mx - lo || 1;
      const rel = (v) => (mx === mn ? 0 : (v - mn) / (mx - mn));
      const colorOf = (v) => {
        const r = rel(v);
        if (r < 0.25) return 'var(--success-color, #43a047)';
        if (r < 0.55) return 'var(--warning-color, #ffa600)';
        return 'var(--error-color, #db4437)';
      };
      // Low buy prices are good, low sell prices are not: colour by the
      // customer's point of view.
      const tone = (v) => (side === 'buy' ? colorOf(v) : colorOf(mx + mn - v));

      const picked = this._pick ? bars.find((b) => b.key === this._pick) : null;
      const focus = picked || bars[0];
      const focusLabel = picked ? `${dayWord(picked)} ${range(picked)}` : `${pt(hass, 'now')}, ${range(bars[0])}`;

      const box = (label, value, sub, extra) => `
        <div class="tile sa-box${extra || ''}">
          <div class="sa-box-l">${escapeHtml(label)}</div>
          <div class="sa-box-v">${fmt(value, 2)}<span class="sa-unit"> ${unit}/kWh</span></div>
          <div class="sa-box-s muted">${sub}</div>
        </div>`;
      const boxes = `
        <div class="sa-boxes">
          ${box(focusLabel, focus[side], `${escapeHtml(pt(hass, other))} ${fmt(focus[other], 2)}`, picked ? ' picked' : '')}
          ${box(pt(hass, 'cheapest'), mn, escapeHtml(atWord(bars[iMin])))}
          ${box(pt(hass, 'priciest'), mx, escapeHtml(atWord(bars[iMax])))}
        </div>`;

      const cols = bars.map((b, i) => {
        const v = b[side];
        const hPct = 10 + 86 * (v - lo) / span;
        const isNow = i === 0;
        const isPick = picked && picked.key === b.key;
        const dim = picked && !isPick;
        const label = (isNow || i === iMin || i === iMax) && !picked
          ? `<div class="sa-blabel" style="bottom:calc(${hPct}% + 2px);">${fmt(v, 2)}</div>` : '';
        const pickLabel = isPick ? `<div class="sa-blabel pick" style="bottom:calc(${hPct}% + 2px);">${fmt(v, 2)}</div>` : '';
        const divider = i > 0 && b.hour === 0
          ? `<div class="sa-midnight"><span>${escapeHtml(pt(hass, 'tomorrow_lc'))}</span></div>` : '';
        const mark = markOf(b);
        const axis = i === 0 ? pt(hass, 'axis_now') : (b.hour % 3 === 0 ? hh(b.hour) : '');
        return `
          <div class="sa-col" data-key="${b.key}" title="${escapeHtml(`${dayWord(b)} ${range(b)}: ${fmt(v, 2)} ${unit}/kWh`)}">
            ${divider}
            <div class="sa-plot">
              ${label}${pickLabel}
              <div class="sa-bar${isNow ? ' now' : ''}${isPick ? ' pick' : ''}"
                   style="height:${hPct}%;background:${tone(v)};${dim ? 'opacity:0.35;' : ''}"></div>
            </div>
            <div class="sa-mark ${mark || ''}"></div>
            <div class="sa-axis">${escapeHtml(axis)}</div>
          </div>`;
      }).join('');

      const anyMark = bars.some((b) => markOf(b));
      const legend = plan ? `
        <div class="sa-legend">
          <span><i class="sa-key buy"></i>${escapeHtml(pt(hass, 'plan_buy'))}</span>
          <span><i class="sa-key sell"></i>${escapeHtml(pt(hass, 'plan_sell'))}</span>
        </div>` : '';

      this._root.innerHTML = `
        <style>${BASE_CSS}${PRICE_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          ${head}
          ${boxes}
          <div class="sa-bars">${cols}</div>
          ${anyMark || plan ? legend : ''}
          <div class="sa-hint muted">${escapeHtml(pt(hass, picked ? 'hint_picked' : 'hint'))}</div>
        </div>
        </ha-card>
      `;

      this._bindSides();
      this._root.querySelectorAll('.sa-col').forEach((col) => {
        col.addEventListener('click', () => {
          const key = col.dataset.key;
          this._pick = (key === this._pick || key === bars[0].key) ? null : key;
          this._redraw();
        });
      });
    }

    _bindSides() {
      this._root.querySelectorAll('.sa-side').forEach((btn) => {
        btn.addEventListener('click', () => {
          this._side = btn.dataset.side;
          this._redraw();
        });
      });
    }
  }

  const PRICE_CSS = `
    .sa-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
    .sa-title { font-size: 17px; font-weight: 500; display: flex; align-items: center; gap: 8px; }
    .sa-sides { display: inline-flex; border: 1px solid var(--divider-color); border-radius: 999px; overflow: hidden; flex-shrink: 0; }
    button.sa-side {
      all: unset; cursor: pointer; padding: 4px 14px; font-size: 14px;
      color: var(--secondary-text-color);
    }
    button.sa-side.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
    .sa-boxes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-bottom: 14px; }
    .sa-box { text-align: left; padding: 10px; min-width: 0; }
    .sa-box.picked { outline: 2px solid var(--primary-color); outline-offset: -2px; }
    .sa-box-l { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sa-box-v { font-size: 22px; font-weight: 600; margin-top: 2px; white-space: nowrap; }
    .sa-unit { font-size: 12px; font-weight: 400; color: var(--secondary-text-color); }
    .sa-box-s { font-size: 13px; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sa-bars { display: flex; gap: 2px; height: 170px; padding-top: 18px; }
    .sa-col { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; position: relative; cursor: pointer; }
    .sa-plot { flex: 1; position: relative; display: flex; align-items: flex-end; }
    .sa-bar { width: 100%; border-radius: 3px 3px 0 0; transition: opacity 0.15s; }
    .sa-bar.now { outline: 2px solid var(--primary-text-color); outline-offset: 1px; }
    .sa-bar.pick { outline: 2px solid var(--primary-color); outline-offset: 1px; }
    .sa-blabel {
      position: absolute; left: 50%; transform: translateX(-50%); font-size: 11px;
      white-space: nowrap; color: var(--primary-text-color); pointer-events: none; z-index: 1;
    }
    .sa-blabel.pick { font-weight: 600; color: var(--primary-color); }
    .sa-midnight {
      position: absolute; left: -2px; top: -18px; bottom: 18px;
      border-left: 1px dashed var(--secondary-text-color); pointer-events: none;
    }
    .sa-midnight span { position: absolute; top: 0; left: 3px; font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; }
    .sa-mark { height: 4px; margin-top: 3px; border-radius: 2px; }
    .sa-mark.buy, .sa-key.buy { background: var(--info-color, #039be5); }
    .sa-mark.sell, .sa-key.sell { background: var(--accent-color, #ff9800); }
    .sa-axis { height: 14px; font-size: 11px; color: var(--secondary-text-color); white-space: nowrap; overflow: visible; margin-top: 1px; }
    .sa-legend { display: flex; gap: 14px; font-size: 13px; color: var(--secondary-text-color); margin-top: 8px; flex-wrap: wrap; }
    .sa-legend span { display: inline-flex; align-items: center; gap: 5px; }
    .sa-key { display: inline-block; width: 12px; height: 4px; border-radius: 2px; }
    .sa-hint { font-size: 13px; margin-top: 6px; }
    @media (max-width: 480px) {
      .sa-box { padding: 8px 6px; }
      .sa-box-v { font-size: 18px; }
      .sa-unit { display: none; }
      .sa-box-l, .sa-box-s { font-size: 12px; }
      .sa-bars { height: 150px; gap: 1px; }
      .sa-blabel { font-size: 10px; }
    }
  `;

  try {
    customElements.define('solar-ai-price-card', SolarAiPriceCard);
    console.info('Solar AI: registered <solar-ai-price-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-price-card>', err);
  }

  // ----------------------------------------------------------- period card
  //
  // v1.35.0 — what was bought and sold in a chosen period: grid import and
  // export with the net total, the battery trades Solar AI made, and the
  // trades themselves. Preset buttons set the from/to dates through the
  // battery_arbitrage.set_report_period service; the dates open their own
  // date pickers.

  const PERIOD_L10N = {
    en: {
      presets: { today: 'Today', this_week: 'This week', this_month: 'This month', last_month: 'Last month', this_year: 'This year' },
      from: 'From', to: 'To', grid: 'Grid', bought: 'Bought', sold: 'Sold', net: 'Net',
      avg: 'avg.', battery: 'Battery trades', charges: 'Grid charges', sales: 'Battery sales',
      trades: 'Trades', date: 'Date', type: 'Type', price: 'Price', amount: 'Amount',
      charge: 'Charge', sale: 'Sale', none: 'No trades in this period.',
      show_all: (n) => `Show all ${n}`, show_less: 'Show fewer',
      newest: (n, total) => `The newest ${n} of ${total} trades are listed.`,
      missing_kwh: (n) => `kWh are missing for ${n} day(s) recorded before they were kept; the amounts include them.`,
      net_hint: 'Sold minus bought.',
      grid_net_hint: 'Bought minus sold.',
      solar: 'Solar', produced: 'Produced', saving: 'Saved',
      saving_hint: 'Solar used by the house and battery at the buy price, plus solar sold at the sell price, at the price when it was produced.',
      missing_solar: (n) => `Solar kWh are missing for ${n} day(s).`,
      missing_saving: (n) => `The solar saving is missing for ${n} day(s).`,
    },
    da: {
      presets: { today: 'I dag', this_week: 'Denne uge', this_month: 'Denne måned', last_month: 'Sidste måned', this_year: 'I år' },
      from: 'Fra', to: 'Til', grid: 'Elnet', bought: 'Købt', sold: 'Solgt', net: 'Netto',
      avg: 'gns.', battery: 'Batterihandel', charges: 'Netopladninger', sales: 'Batterisalg',
      trades: 'Handler', date: 'Dato', type: 'Type', price: 'Pris', amount: 'Beløb',
      charge: 'Opladning', sale: 'Salg', none: 'Ingen handler i perioden.',
      show_all: (n) => `Vis alle ${n}`, show_less: 'Vis færre',
      newest: (n, total) => `De nyeste ${n} af ${total} handler vises.`,
      missing_kwh: (n) => `kWh mangler for ${n} dag(e) registreret før de blev gemt; beløbene er med.`,
      net_hint: 'Solgt minus købt.',
      grid_net_hint: 'Købt minus solgt.',
      solar: 'Sol', produced: 'Produceret', saving: 'Sparet',
      saving_hint: 'Sol brugt af huset og batteriet til købsprisen plus sol solgt til salgsprisen, til prisen da den blev produceret.',
      missing_solar: (n) => `Sol-kWh mangler for ${n} dag(e).`,
      missing_saving: (n) => `Solens besparelse mangler for ${n} dag(e).`,
    },
  };
  function plt(hass, key, ...args) {
    const lang = hass && hass.language ? hass.language.slice(0, 2) : 'en';
    const table = PERIOD_L10N[lang] || PERIOD_L10N.en;
    const entry = key in table ? table[key] : PERIOD_L10N.en[key];
    return typeof entry === 'function' ? entry(...args) : entry;
  }

  const PERIOD_PRESETS = ['today', 'this_week', 'this_month', 'last_month', 'this_year'];

  // Same rules as the coordinator's report_period_for().
  function presetRange(preset, today) {
    const d = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`;
    if (preset === 'today') return [iso(d), iso(d)];
    if (preset === 'this_week') {
      const monday = new Date(d); monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
      return [iso(monday), iso(d)];
    }
    if (preset === 'this_month') return [iso(new Date(d.getFullYear(), d.getMonth(), 1)), iso(d)];
    if (preset === 'last_month') {
      return [iso(new Date(d.getFullYear(), d.getMonth() - 1, 1)), iso(new Date(d.getFullYear(), d.getMonth(), 0))];
    }
    if (preset === 'this_year') return [iso(new Date(d.getFullYear(), 0, 1)), iso(d)];
    return [null, null];
  }

  class SolarAiPeriodCard extends SolarAiBaseCard {
    constructor() {
      super();
      this._showAll = false;
    }

    setConfig(config) {
      super.setConfig(config);
      if (!config.entity) throw new Error('entity is required');
    }

    _watchedEntities() {
      const c = this._config;
      return [c.entity, c.start_entity, c.end_entity].filter(Boolean);
    }
    getCardSize() { return 8; }

    _redraw() {
      try { this._render(); this._applyCardStyle(); } catch (err) {
        console.error('Solar AI card render error (' + this.tagName + '):', err);
      }
    }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const a = (k, f) => attr(hass, c.entity, k, f);
      const unit = currency(hass, c.entity) || 'DKK';
      const money = (v) => (Number.isFinite(Number(v)) ? `${fmt(Number(v), 2)} ${unit}` : '–');
      const kwh = (v) => (Number.isFinite(Number(v)) ? `${fmt(Number(v), 1)} kWh` : '–');
      const perKwh = (v) => (v === null || v === undefined ? '' : `${plt(hass, 'avg')} ${fmt(Number(v), 2)} ${unit}/kWh`);
      const dmy = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '–');

      const start = a('start', '');
      const end = a('end', '');
      const today = new Date();
      const presetBtns = PERIOD_PRESETS.map((p) => {
        const [s, e] = presetRange(p, today);
        const on = s === start && e === end;
        return `<button class="sa-chip${on ? ' on' : ''}" data-preset="${p}">${escapeHtml(plt(hass, 'presets')[p])}</button>`;
      }).join('');

      // v1.40.0 — grid net as on the electricity bill: bought minus sold.
      // A missing attribute (sensor unavailable) is NaN, shown as '–'.
      const num = (k) => { const v = a(k, null); return v === null || v === undefined || v === '' ? NaN : Number(v); };
      const net = num('import_cost') - num('export_income');
      const netColor = !Number.isFinite(net) ? '' : net > 0 ? 'var(--error-color, #db4437)' : 'var(--success-color, #43a047)';
      const bNet = Number(a('battery_net', 0));
      const bColor = bNet >= 0 ? 'var(--success-color, #43a047)' : 'var(--error-color, #db4437)';
      const missing = Number(a('days_without_kwh', 0));
      const noKwh = missing > 0 && missing >= Number(a('days', 0));
      const gridKwh = (v) => (noKwh ? '– kWh' : kwh(v));
      const solarMissing = Number(a('solar_days_without_kwh', 0));
      const savingV = num('solar_saving');
      const savingMissing = Number(a('solar_saving_days_without_data', 0));
      const savingColor = Number.isFinite(savingV) && savingV >= 0 ? 'var(--success-color, #43a047)' : '';

      const tile = (label, value, sub, color) => `
        <div class="tile sa-ptile">
          <div class="sa-pl">${escapeHtml(label)}</div>
          <div class="sa-pv"${color ? ` style="color:${color};"` : ''}>${value}</div>
          <div class="sa-ps muted">${sub}</div>
        </div>`;

      const trades = a('trades', []) || [];
      const count = Number(a('trades_count', trades.length));
      const rows = (this._showAll ? trades : trades.slice(0, 15)).map((t) => {
        const isCharge = t.type === 'charge';
        const ts = String(t.start_ts || '');
        return `<tr>
          <td>${escapeHtml(dmy(ts.slice(0, 10)))} ${escapeHtml(ts.slice(11, 16))}–${escapeHtml(String(t.end_ts || '').slice(11, 16))}</td>
          <td><span class="sa-dot ${isCharge ? 'buy' : 'sell'}"></span>${escapeHtml(plt(hass, isCharge ? 'charge' : 'sale'))}</td>
          <td class="r">${fmt(Number(t.kwh), 2)}</td>
          <td class="r">${fmt(Number(t.price), 2)}</td>
          <td class="r">${isCharge ? '−' : '+'}${fmt(Number(t.dkk), 2)}</td>
        </tr>`;
      }).join('');
      const toggle = trades.length > 15
        ? `<button class="sa-more" data-more="1">${escapeHtml(this._showAll ? plt(hass, 'show_less') : plt(hass, 'show_all', trades.length))}</button>` : '';
      const capped = count > trades.length ? `<div class="sa-note muted">${escapeHtml(plt(hass, 'newest', trades.length, count))}</div>` : '';
      const table = trades.length ? `
        <div class="sa-twrap"><table class="sa-trades">
          <thead><tr><th>${escapeHtml(plt(hass, 'date'))}</th><th>${escapeHtml(plt(hass, 'type'))}</th>
            <th class="r">kWh</th><th class="r">${escapeHtml(plt(hass, 'price'))}</th><th class="r">${escapeHtml(unit)}</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>${toggle}${capped}` : `<div class="muted sa-note">${escapeHtml(plt(hass, 'none'))}</div>`;

      this._root.innerHTML = `
        <style>${BASE_CSS}${PERIOD_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div class="sa-ptitle">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-text-color)'};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : ''}
          <div class="sa-chips">${presetBtns}</div>
          <div class="sa-dates">
            <button class="sa-date" data-entity="${escapeHtml(c.start_entity || '')}">${escapeHtml(plt(hass, 'from'))} <b>${escapeHtml(dmy(start))}</b></button>
            <button class="sa-date" data-entity="${escapeHtml(c.end_entity || '')}">${escapeHtml(plt(hass, 'to'))} <b>${escapeHtml(dmy(end))}</b></button>
          </div>

          <div class="sa-sec">${escapeHtml(plt(hass, 'grid'))}</div>
          <div class="sa-ptiles">
            ${tile(plt(hass, 'bought'), money(a('import_cost')), `${gridKwh(a('import_kwh'))}<br>${perKwh(a('import_avg_price'))}`)}
            ${tile(plt(hass, 'sold'), money(a('export_income')), `${gridKwh(a('export_kwh'))}<br>${perKwh(a('export_avg_price'))}`)}
            ${tile(plt(hass, 'net'), money(net), escapeHtml(plt(hass, 'grid_net_hint')), netColor)}
          </div>
          ${missing > 0 ? `<div class="sa-note muted">${escapeHtml(plt(hass, 'missing_kwh', missing))}</div>` : ''}

          <div class="sa-sec">${escapeHtml(plt(hass, 'solar'))}</div>
          <div class="sa-ptiles two">
            ${tile(plt(hass, 'produced'), solarMissing >= Number(a('days', 0)) && solarMissing > 0 ? '– kWh' : kwh(a('solar_kwh')), '')}
            ${tile(plt(hass, 'saving'), money(savingV), escapeHtml(plt(hass, 'saving_hint')), savingColor)}
          </div>
          ${solarMissing > 0 ? `<div class="sa-note muted">${escapeHtml(plt(hass, 'missing_solar', solarMissing))}</div>` : ''}
          ${savingMissing > 0 ? `<div class="sa-note muted">${escapeHtml(plt(hass, 'missing_saving', savingMissing))}</div>` : ''}

          <div class="sa-sec">${escapeHtml(plt(hass, 'battery'))}</div>
          <div class="sa-ptiles">
            ${tile(plt(hass, 'charges'), money(a('battery_charge_cost')), `${a('battery_charges', 0)} × · ${kwh(a('battery_charge_kwh'))}`)}
            ${tile(plt(hass, 'sales'), money(a('battery_sale_income')), `${a('battery_sales', 0)} × · ${kwh(a('battery_sale_kwh'))}`)}
            ${tile(plt(hass, 'net'), money(bNet), escapeHtml(plt(hass, 'net_hint')), bColor)}
          </div>

          <div class="sa-sec">${escapeHtml(plt(hass, 'trades'))}</div>
          ${table}
        </div>
        </ha-card>
      `;

      this._root.querySelectorAll('.sa-chip').forEach((btn) => {
        btn.addEventListener('click', () => {
          callService(hass, c.service_domain || 'battery_arbitrage', 'set_report_period', { preset: btn.dataset.preset });
        });
      });
      this._root.querySelectorAll('.sa-date').forEach((btn) => {
        btn.addEventListener('click', () => { if (btn.dataset.entity) moreInfo(this, btn.dataset.entity); });
      });
      const more = this._root.querySelector('.sa-more');
      if (more) more.addEventListener('click', () => { this._showAll = !this._showAll; this._redraw(); });
    }
  }

  const PERIOD_CSS = `
    .sa-ptitle { font-size: 17px; font-weight: 500; display: flex; align-items: center; gap: 8px; margin-bottom: 10px; }
    .sa-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
    button.sa-chip, button.sa-date, button.sa-more {
      all: unset; cursor: pointer; box-sizing: border-box; font-size: 14px;
      padding: 5px 12px; border-radius: 999px; border: 1px solid var(--divider-color);
      color: var(--primary-text-color);
    }
    button.sa-chip.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
    .sa-dates { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 4px; }
    button.sa-date { color: var(--secondary-text-color); }
    button.sa-date b { color: var(--primary-text-color); font-weight: 500; }
    .sa-sec { font-size: 15px; font-weight: 500; margin: 14px 0 6px; }
    .sa-ptiles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
    .sa-ptiles.two { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); }
    .sa-ptile { text-align: left; padding: 10px; min-width: 0; }
    .sa-pl { font-size: 13px; color: var(--secondary-text-color); }
    .sa-pv { font-size: 20px; font-weight: 600; margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .sa-ps { font-size: 12px; margin-top: 2px; line-height: 1.4; }
    .sa-note { font-size: 13px; margin-top: 6px; }
    .sa-twrap { overflow-x: auto; }
    table.sa-trades { width: 100%; border-collapse: collapse; font-size: 14px; }
    .sa-trades th { text-align: left; font-weight: 500; color: var(--secondary-text-color); padding: 4px 6px; border-bottom: 1px solid var(--divider-color); white-space: nowrap; }
    .sa-trades td { padding: 5px 6px; border-bottom: 1px solid var(--divider-color); white-space: nowrap; }
    .sa-trades .r { text-align: right; font-variant-numeric: tabular-nums; }
    .sa-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
    .sa-dot.buy { background: var(--info-color, #039be5); }
    .sa-dot.sell { background: var(--accent-color, #ff9800); }
    button.sa-more { margin-top: 8px; font-size: 13px; }
    @media (max-width: 480px) {
      .sa-ptile { padding: 8px 6px; }
      .sa-pv { font-size: 16px; }
      .sa-trades { font-size: 13px; }
      .sa-trades th, .sa-trades td { padding: 4px 3px; }
    }
  `;

  try {
    customElements.define('solar-ai-period-card', SolarAiPeriodCard);
    console.info('Solar AI: registered <solar-ai-period-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-period-card>', err);
  }

  // -------------------------------------------------------------- log card
  //
  // v1.35.0 — a list attribute shown as a table in the same style as the
  // period card's trade list. Columns come from the config:
  //   columns: [{ field, label, format, decimals, unit }]
  // format: datetime | time | minutes | number (default: text).

  const LOG_L10N = {
    en: { show_all: (n) => `Show all ${n}`, show_less: 'Show fewer', shown: (n, total) => `The newest ${n} of ${total} are listed.` },
    da: { show_all: (n) => `Vis alle ${n}`, show_less: 'Vis færre', shown: (n, total) => `De nyeste ${n} af ${total} vises.` },
  };
  function lgt(hass, key, ...args) {
    const lang = hass && hass.language ? hass.language.slice(0, 2) : 'en';
    const table = LOG_L10N[lang] || LOG_L10N.en;
    const entry = key in table ? table[key] : LOG_L10N.en[key];
    return typeof entry === 'function' ? entry(...args) : entry;
  }

  function logCell(value, col) {
    if (value === undefined || value === null || value === '') return '–';
    const pad = (n) => String(n).padStart(2, '0');
    if (col.format === 'datetime' || col.format === 'time') {
      const d = new Date(value);
      if (isNaN(d.getTime())) return escapeHtml(String(value));
      const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
      return col.format === 'time' ? time
        : `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()} ${time}`;
    }
    if (col.format === 'minutes') return `${fmt(Number(value), 0)} min`;
    if (col.format === 'number') {
      const n = Number(value);
      return Number.isFinite(n) ? fmt(n, col.decimals === undefined ? 2 : col.decimals) + (col.unit ? ` ${escapeHtml(col.unit)}` : '') : '–';
    }
    return escapeHtml(String(value));
  }

  class SolarAiLogCard extends SolarAiBaseCard {
    constructor() {
      super();
      this._showAll = false;
    }

    setConfig(config) {
      super.setConfig(config);
      if (!config.entity || !Array.isArray(config.columns)) throw new Error('entity and columns are required');
    }

    _watchedEntities() { return [this._config.entity]; }
    getCardSize() { return 6; }

    _redraw() {
      try { this._render(); this._applyCardStyle(); } catch (err) {
        console.error('Solar AI card render error (' + this.tagName + '):', err);
      }
    }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const items = attr(hass, c.entity, c.attribute || 'events', []) || [];
      const total = parseInt(state(hass, c.entity), 10);
      const limit = c.rows || 10;
      const shown = this._showAll ? items : items.slice(0, limit);
      const num = (col) => col.format === 'number' || col.format === 'minutes';

      const head = c.columns.map((col) => `<th${num(col) ? ' class="r"' : ''}>${escapeHtml(col.label || col.field)}</th>`).join('');
      const rows = shown.map((it) => `<tr>${c.columns.map((col) =>
        `<td${num(col) ? ' class="r"' : ''}>${logCell(it[col.field], col)}</td>`).join('')}</tr>`).join('');
      const toggle = items.length > limit
        ? `<button class="sa-more">${escapeHtml(this._showAll ? lgt(hass, 'show_less') : lgt(hass, 'show_all', items.length))}</button>` : '';
      const capped = Number.isFinite(total) && total > items.length
        ? `<div class="sa-note muted">${escapeHtml(lgt(hass, 'shown', items.length, total))}</div>` : '';
      const body = items.length ? `
          <div class="sa-twrap"><table class="sa-trades">
            <thead><tr>${head}</tr></thead><tbody>${rows}</tbody>
          </table></div>${toggle}${capped}`
        : `<div class="sa-note muted">${escapeHtml(c.empty || '')}</div>`;

      this._root.innerHTML = `
        <style>${BASE_CSS}${PERIOD_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div class="sa-ptitle">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-text-color)'};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : ''}
          ${body}
          ${c.note && items.length ? `<div class="sa-note muted">${escapeHtml(c.note)}</div>` : ''}
        </div>
        </ha-card>
      `;
      const more = this._root.querySelector('.sa-more');
      if (more) more.addEventListener('click', () => { this._showAll = !this._showAll; this._redraw(); });
    }
  }
  try {
    customElements.define('solar-ai-log-card', SolarAiLogCard);
    console.info('Solar AI: registered <solar-ai-log-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-log-card>', err);
  }

  // ---------------------------------------------------------- entities card

  const DOMAIN_ICONS = {
    number: 'mdi:numeric', switch: 'mdi:toggle-switch-outline', sensor: 'mdi:information-outline',
    binary_sensor: 'mdi:checkbox-blank-circle-outline', select: 'mdi:format-list-bulleted',
    text: 'mdi:form-textbox', date: 'mdi:calendar', time: 'mdi:clock-outline',
  };

  class SolarAiEntitiesCard extends SolarAiBaseCard {
    _watchedEntities() {
      return (this._config.entities || [])
        .filter((row) => typeof row === 'object' && row.entity)
        .map((row) => row.entity);
    }
    getCardSize() { return Math.max(1, (this._config.entities || []).length / 2); }

    _rowValue(hass, entityId) {
      const st = hass.states[entityId];
      if (!st) return { text: '–', pill: null };
      if (entityId.startsWith('binary_sensor.') || entityId.startsWith('switch.')) {
        const on = st.state === 'on';
        return { text: '', pill: { on, label: on ? 'On' : 'Off' } };
      }
      const unit = (st.attributes && st.attributes.unit_of_measurement) || '';
      return { text: unit ? `${st.state} ${unit}` : st.state, pill: null };
    }

    _render() {
      const c = this._config;
      const hass = this._hass;
      if (!hass) return;
      const cardColorRaw = NAMED_COLORS[c.icon_color] || c.icon_color || 'var(--primary-color)';

      // Help texts are kept in a side array and referenced by index (not
      // embedded in a data-* attribute) so arbitrary punctuation/length in
      // the explainer text can't break HTML attribute quoting.
      const helpTexts = [];
      const rowsHtml = (c.entities || []).map((row) => {
        if (typeof row === 'string') row = { entity: row };
        if (row.type === 'divider') return '<div style="border-top:1px solid var(--divider-color);margin:6px 0;"></div>';
        if (row.type === 'section') {
          return `<div style="font-size:12px;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.04em;margin:10px 0 2px;">${escapeHtml(row.label || '')}</div>`;
        }
        const st = hass.states[row.entity];
        const name = row.name || (st && st.attributes && st.attributes.friendly_name) || row.entity;
        const domain = (row.entity || '').split('.')[0];
        const icon = row.icon || (st && st.attributes && st.attributes.icon) || DOMAIN_ICONS[domain] || 'mdi:help-circle-outline';
        const rowColor = NAMED_COLORS[row.icon_color] || row.icon_color || cardColorRaw;
        let { text, pill } = this._rowValue(hass, row.entity);
        // A row may name what to show while its entity is unavailable on
        // purpose, e.g. a price setting the supplier's price already covers.
        if (row.unavailable_text && st && st.state === 'unavailable') {
          text = row.unavailable_text;
          pill = null;
        }
        const valueHtml = pill
          ? `<span style="font-size:13px;padding:2px 10px;border-radius:10px;background:${pill.on ? 'var(--success-color)' : 'var(--secondary-background-color, rgba(127,127,127,0.15))'};color:${pill.on ? 'white' : 'var(--secondary-text-color)'};">${pill.label}</span>`
          : `<span style="font-size:15px;">${escapeHtml(text)}</span>`;
        let helpBtnHtml = '';
        if (row.help) {
          const idx = helpTexts.length;
          helpTexts.push({ title: name, text: row.help });
          helpBtnHtml = `<button class="sa-help-btn" type="button" data-help-idx="${idx}" aria-label="Help">?</button>`;
        }
        return `
          <div class="sa-erow" data-entity="${escapeHtml(row.entity || '')}" style="display:flex;align-items:center;gap:12px;padding:8px 0;cursor:pointer;">
            <div style="width:34px;height:34px;min-width:34px;border-radius:50%;background:color-mix(in srgb, ${rowColor} 18%, transparent);display:flex;align-items:center;justify-content:center;">
              <ha-icon icon="${escapeHtml(icon)}" style="color:${rowColor};--mdc-icon-size:19px;"></ha-icon>
            </div>
            <div style="flex:1;min-width:0;display:flex;align-items:center;gap:7px;">
              <span style="font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(name)}</span>
              ${helpBtnHtml}
            </div>
            <div style="text-align:right;">${valueHtml}</div>
          </div>`;
      }).join('');

      this._root.innerHTML = `
        <style>${BASE_CSS}</style>
        <ha-card>
        <div class="sa-inner">
          ${c.title ? `<div style="font-size:17px;font-weight:500;margin-bottom:6px;display:flex;align-items:center;gap:8px;">${c.icon ? `<ha-icon icon="${escapeHtml(c.icon)}" style="color:${cardColorRaw};"></ha-icon>` : ''}${escapeHtml(c.title)}</div>` : ''}
          ${c.subtitle ? `<div class="muted" style="font-size:14px;margin-bottom:6px;">${escapeHtml(c.subtitle)}</div>` : ''}
          <div>${rowsHtml}</div>
        </div>
        </ha-card>
      `;

      this._root.querySelectorAll('.sa-erow[data-entity]').forEach((row) => {
        row.addEventListener('click', () => moreInfo(this, row.dataset.entity));
      });
      this._root.querySelectorAll('.sa-help-btn[data-help-idx]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();  // don't also trigger the row's moreInfo
          const item = helpTexts[Number(btn.dataset.helpIdx)];
          if (item) showHelpDialog(hass, item.title, item.text);
        });
      });
    }
  }
  try {
    customElements.define('solar-ai-entities-card', SolarAiEntitiesCard);
    console.info('Solar AI: registered <solar-ai-entities-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-entities-card>', err);
  }

  // ------------------------------------------------------- schedule cards
  //
  // Replaces the old stack of 4× solar-ai-entities-card (11 rows each) + a
  // markdown summary table for the EV "Skema 1–4" charge schedules with one
  // compact, touch-friendly card per slot. Each slot is backed entirely by the
  // durable per-slot entities the integration already exposes — no new state:
  //   switch.<prefix>_<n>_aktiveret          on/off
  //   select.<prefix>_<n>_tilstand           pv | pv_battery | full
  //   time.<prefix>_<n>_starttid / _sluttid  HH:MM:SS
  //   switch.<prefix>_<n>_<weekday>          on/off  (Danish ASCII ids)
  // The chrome strings localize off hass.language (the JS bundle is shared by
  // both language-forked dashboards); entity ids are language-independent.

  const SCHED_ACCENT = NAMED_COLORS.purple; // '#9c27b0' — matches icon_color:purple used today
  const SCHED_TINT = 'color-mix(in srgb, ' + SCHED_ACCENT + ' 12%, transparent)';
  const SCHED_BORDER = 'color-mix(in srgb, ' + SCHED_ACCENT + ' 40%, transparent)';
  const SCHED_WEEKDAYS = ['mandag', 'tirsdag', 'onsdag', 'torsdag', 'fredag', 'lordag', 'sondag'];

  const SCHED_L10N = {
    en: {
      header: 'Scheduled charging',
      subtitle: 'Four schedules. Enable one or more and set EV mode to "Scheduled" to use them.',
      bannerTitle: 'Schedules are inactive right now',
      bannerText: 'Schedules only control charging when EV mode is "Scheduled". Changes here don’t affect the active charging session.',
      active: 'Active', inactive: 'Inactive', noDays: 'No days selected, not running', start: 'Start', end: 'End',
      slot: (n) => 'Schedule ' + n, add: (n) => 'Add schedule ' + n,
      modes: { pv: 'PV', pv_battery: 'PV+Bat', full: 'Full' },
      days: [['Mo', 'Monday'], ['Tu', 'Tuesday'], ['We', 'Wednesday'], ['Th', 'Thursday'], ['Fr', 'Friday'], ['Sa', 'Saturday'], ['Su', 'Sunday']],
    },
    da: {
      header: 'Planlagt opladning',
      subtitle: '4 skemaer. Aktivér et eller flere og sæt EV-tilstand til "Planlagt" for at bruge dem.',
      bannerTitle: 'Skemaer er inaktive lige nu',
      bannerText: 'Skemaerne styrer kun opladningen når EV-tilstand er "Planlagt". Ændringer her påvirker ikke den aktive opladning.',
      active: 'Aktiv', inactive: 'Inaktiv', noDays: 'Ingen dage valgt, kører ikke', start: 'Start', end: 'Slut',
      slot: (n) => 'Skema ' + n, add: (n) => 'Tilføj skema ' + n,
      modes: { pv: 'PV', pv_battery: 'PV+Bat', full: 'Full' },
      days: [['Ma', 'Mandag'], ['Ti', 'Tirsdag'], ['On', 'Onsdag'], ['To', 'Torsdag'], ['Fr', 'Fredag'], ['Lø', 'Lørdag'], ['Sø', 'Søndag']],
    },
  };

  function schedToMin(hhmm) {
    const p = String(hhmm || '').split(':');
    return (parseInt(p[0], 10) || 0) * 60 + (parseInt(p[1], 10) || 0);
  }

  class SolarAiScheduleCard extends SolarAiBaseCard {
    _prefix() { return (this._config && this._config.prefix) || 'solar_ai_skema'; }
    _slots() { return Math.max(1, (this._config && this._config.slots) || 4); }
    _scheduledState() { return (this._config && this._config.scheduled_state) || 'scheduled'; }

    _slotEntities(n) {
      const p = this._prefix();
      const days = {};
      SCHED_WEEKDAYS.forEach((d) => { days[d] = `switch.${p}_${n}_${d}`; });
      return {
        enabled: `switch.${p}_${n}_aktiveret`,
        mode: `select.${p}_${n}_tilstand`,
        start: `time.${p}_${n}_starttid`,
        end: `time.${p}_${n}_sluttid`,
        days,
      };
    }

    _watchedEntities() {
      const ids = [];
      if (this._config && this._config.mode_entity) ids.push(this._config.mode_entity);
      for (let n = 1; n <= this._slots(); n++) {
        const e = this._slotEntities(n);
        ids.push(e.enabled, e.mode, e.start, e.end);
        SCHED_WEEKDAYS.forEach((d) => ids.push(e.days[d]));
      }
      return ids;
    }

    getCardSize() { return 2 + this._slots() * 3; }

    _txt() {
      const lang = (this._hass && this._hass.language && this._hass.language.slice(0, 2)) || 'en';
      return SCHED_L10N[lang] || SCHED_L10N.en;
    }

    _segsHtml(startState, endState, enabled) {
      const s = schedToMin(startState), e = schedToMin(endState);
      const fill = enabled ? SCHED_ACCENT : 'var(--disabled-text-color, rgba(127,127,127,0.4))';
      let segs = [];
      if (e > s) segs = [[s / 1440 * 100, (e - s) / 1440 * 100]];
      else segs = [[s / 1440 * 100, 100 - s / 1440 * 100], [0, e / 1440 * 100]];
      return segs.map(([left, width]) =>
        `<div style="position:absolute;top:0;height:100%;left:${left}%;width:${width}%;background:${fill};border-radius:3px;"></div>`
      ).join('');
    }

    _slotHtml(n, T) {
      const hass = this._hass;
      const e = this._slotEntities(n);
      const enabled = state(hass, e.enabled) === 'on';
      const modeVal = state(hass, e.mode);
      const startState = state(hass, e.start) || '00:00:00';
      const endState = state(hass, e.end) || '00:00:00';
      const isEmpty = !enabled && startState === endState;

      if (isEmpty) {
        return `<button data-act="add" data-slot="${n}" style="all:unset;box-sizing:border-box;cursor:pointer;border:1.5px dashed var(--divider-color);border-radius:18px;padding:28px 20px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;min-height:220px;color:var(--secondary-text-color);background:var(--secondary-background-color, rgba(127,127,127,0.04));">
          <div style="width:38px;height:38px;border-radius:50%;background:var(--divider-color);display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:300;color:var(--secondary-text-color);">+</div>
          <div style="font-size:15px;font-weight:500;">${escapeHtml(T.add(n))}</div>
        </button>`;
      }

      const trackBg = enabled ? SCHED_ACCENT : 'var(--divider-color)';
      // An enabled schedule with no weekday selected never runs: the
      // controller skips slots without days. Say so instead of "Active".
      const noDays = enabled && !SCHED_WEEKDAYS.some((d) => state(hass, e.days[d]) === 'on');
      const statusText = noDays ? T.noDays : (enabled ? T.active : T.inactive);
      const statusColor = noDays ? 'var(--warning-color)'
        : (enabled ? 'var(--success-color)' : 'var(--secondary-text-color)');
      const modeChips = ['pv', 'pv_battery', 'full'].map((m) => {
        const active = m === modeVal;
        return `<button data-act="mode" data-ent="${e.mode}" data-opt="${m}" style="flex:1;padding:10px 6px;min-height:44px;border-radius:10px;font-size:13px;font-weight:600;cursor:pointer;border:1px solid ${active ? SCHED_ACCENT : 'var(--divider-color)'};background:${active ? SCHED_ACCENT : 'transparent'};color:${active ? '#fff' : 'var(--secondary-text-color)'};">${escapeHtml(T.modes[m] || m)}</button>`;
      }).join('');

      const timeBoxStyle = `display:block;border:1.5px solid ${enabled ? SCHED_BORDER : 'var(--divider-color)'};background:${enabled ? SCHED_TINT : 'var(--secondary-background-color, rgba(127,127,127,0.08))'};border-radius:12px;padding:10px 12px;min-height:48px;box-sizing:border-box;cursor:pointer;`;
      const microLabel = 'font-size:11px;font-weight:600;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.04em;';
      const dot = `width:8px;height:8px;min-width:8px;border-radius:50%;background:${SCHED_ACCENT};`;
      const timeInput = 'font:inherit;font-size:20px;font-weight:700;border:none;background:none;padding:0;color:var(--primary-text-color);color-scheme:light dark;-webkit-appearance:none;cursor:pointer;width:100%;';

      const dayChips = SCHED_WEEKDAYS.map((d, i) => {
        const active = state(hass, e.days[d]) === 'on';
        const [letter, full] = T.days[i];
        return `<button data-act="day" data-ent="${e.days[d]}" title="${escapeHtml(full)}" style="flex:1;min-width:0;height:40px;border-radius:20px;font-size:12px;font-weight:600;cursor:pointer;border:1px solid ${active ? SCHED_ACCENT : 'var(--divider-color)'};background:${active ? SCHED_ACCENT : 'transparent'};color:${active ? '#fff' : 'var(--secondary-text-color)'};">${escapeHtml(letter)}</button>`;
      }).join('');

      return `<div style="background:var(--card-background-color);border-radius:18px;padding:20px;box-shadow:0 1px 2px rgba(20,20,30,0.06),0 1px 12px rgba(20,20,30,0.07);box-sizing:border-box;">
        <div style="display:flex;align-items:center;gap:12px;">
          <div style="width:36px;height:36px;min-width:36px;border-radius:50%;background:${SCHED_TINT};color:${SCHED_ACCENT};display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;">${n}</div>
          <div style="flex:1;min-width:0;">
            <div style="font-size:16px;font-weight:600;color:var(--primary-text-color);">${escapeHtml(T.slot(n))}</div>
            <div style="font-size:13px;font-weight:600;color:${statusColor};margin-top:1px;">${escapeHtml(statusText)}</div>
          </div>
          <button data-act="toggle" data-ent="${e.enabled}" style="all:unset;box-sizing:border-box;cursor:pointer;width:46px;height:28px;border-radius:14px;padding:3px;display:flex;align-items:center;background:${trackBg};transition:background .15s;">
            <span style="display:block;width:22px;height:22px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,0.3);transform:translateX(${enabled ? '18px' : '0px'});transition:transform .15s;"></span>
          </button>
        </div>
        <div style="opacity:${enabled ? 1 : 0.45};">
          <div style="display:flex;gap:6px;margin-top:16px;">${modeChips}</div>
          <div style="margin-top:16px;">
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
              <label style="${timeBoxStyle}">
                <span style="${microLabel}">${escapeHtml(T.start)}</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:2px;">
                  <span style="${dot}"></span>
                  <input data-act="time" data-ent="${e.start}" type="time" value="${escapeHtml(startState.slice(0, 5))}" style="${timeInput}">
                </div>
              </label>
              <label style="${timeBoxStyle}">
                <span style="${microLabel}">${escapeHtml(T.end)}</span>
                <div style="display:flex;align-items:center;gap:8px;margin-top:2px;">
                  <span style="${dot}"></span>
                  <input data-act="time" data-ent="${e.end}" type="time" value="${escapeHtml(endState.slice(0, 5))}" style="${timeInput}">
                </div>
              </label>
            </div>
            <div style="position:relative;height:6px;background:var(--secondary-background-color, rgba(127,127,127,0.15));border-radius:3px;margin-top:12px;">${this._segsHtml(startState, endState, enabled)}</div>
          </div>
          <div style="display:flex;gap:6px;margin-top:16px;">${dayChips}</div>
        </div>
      </div>`;
    }

    _seedSlot(n) {
      const hass = this._hass;
      const p = this._prefix();
      callService(hass, 'select', 'select_option', { entity_id: `select.${p}_${n}_tilstand`, option: 'pv' });
      callService(hass, 'time', 'set_value', { entity_id: `time.${p}_${n}_starttid`, time: '06:00:00' });
      callService(hass, 'time', 'set_value', { entity_id: `time.${p}_${n}_sluttid`, time: '22:00:00' });
      ['mandag', 'tirsdag', 'onsdag', 'torsdag', 'fredag'].forEach((d) =>
        callService(hass, 'switch', 'turn_on', { entity_id: `switch.${p}_${n}_${d}` }));
      ['lordag', 'sondag'].forEach((d) =>
        callService(hass, 'switch', 'turn_off', { entity_id: `switch.${p}_${n}_${d}` }));
      callService(hass, 'switch', 'turn_on', { entity_id: `switch.${p}_${n}_aktiveret` });
    }

    _render() {
      const hass = this._hass;
      if (!hass) return;
      const T = this._txt();
      const c = this._config || {};
      const slots = this._slots();

      const showBanner = c.mode_entity
        ? state(hass, c.mode_entity) !== this._scheduledState()
        : false;
      const bannerHtml = showBanner ? `
        <div style="display:flex;align-items:flex-start;gap:12px;background:var(--warning-color);border-radius:14px;padding:14px 16px;margin:18px 0;">
          <div style="width:26px;height:26px;min-width:26px;border-radius:50%;background:rgba(0,0,0,0.15);color:#000;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:700;">!</div>
          <div>
            <div style="font-size:15px;font-weight:600;color:#000;">${escapeHtml(T.bannerTitle)}</div>
            <div style="font-size:14px;color:#000;margin-top:2px;line-height:1.5;">${escapeHtml(T.bannerText)}</div>
          </div>
        </div>` : '';

      let cards = '';
      for (let n = 1; n <= slots; n++) cards += this._slotHtml(n, T);

      this._root.innerHTML = `
        <style>:host{display:block;width:100%;box-sizing:border-box;}</style>
        <div style="max-width:920px;margin:0 auto;box-sizing:border-box;">
          <div style="margin-bottom:6px;">
            <div style="font-size:26px;font-weight:600;letter-spacing:-0.01em;color:var(--primary-text-color);">${escapeHtml(c.title || T.header)}</div>
            <div style="font-size:15px;color:var(--secondary-text-color);margin-top:4px;line-height:1.5;">${escapeHtml(c.subtitle || T.subtitle)}</div>
          </div>
          ${bannerHtml}
          <div style="display:grid;gap:16px;margin-top:18px;grid-template-columns:repeat(auto-fit, minmax(280px, 1fr));">${cards}</div>
        </div>`;

      this._root.querySelectorAll('[data-act]').forEach((el) => {
        const act = el.dataset.act;
        if (act === 'time') {
          el.addEventListener('change', () => {
            const v = el.value;
            if (v) callService(hass, 'time', 'set_value', { entity_id: el.dataset.ent, time: v.length === 5 ? v + ':00' : v });
          });
        } else if (act === 'add') {
          el.addEventListener('click', () => this._seedSlot(Number(el.dataset.slot)));
        } else if (act === 'mode') {
          el.addEventListener('click', () => callService(hass, 'select', 'select_option', { entity_id: el.dataset.ent, option: el.dataset.opt }));
        } else if (act === 'toggle' || act === 'day') {
          el.addEventListener('click', () => callService(hass, 'switch', 'toggle', { entity_id: el.dataset.ent }));
        }
      });
    }
  }
  try {
    customElements.define('solar-ai-schedule-card', SolarAiScheduleCard);
    console.info('Solar AI: registered <solar-ai-schedule-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-schedule-card>', err);
  }

  // ----------------------------------------------------------- view wrapper
  //
  // Hosts an arbitrary list of child cards — native HA cards (entities,
  // markdown, history-graph, …) and our own alike — and caps + centers the
  // WHOLE stack at a single consistent width. This is what card-mod's
  // `:host { max-width: 1000px; margin: 0 auto; }` trick did in the original
  // dashboard: a native card has no way to size itself, so the cap has to be
  // applied once, at the wrapper, not per-card — putting a max-width only on
  // our OWN element types left every native card (e.g. a plain `entities`
  // list) flush against the screen edge while ours floated centered next to
  // it, which is what looked broken. Built with `loadCardHelpers()`, HA's
  // own public, documented API for a custom card to host other cards — the
  // same mechanism third-party layout cards use, so this isn't a private-API
  // hack.
  class SolarAiViewCard extends HTMLElement {
    constructor() {
      super();
      this._root = this.attachShadow({ mode: 'open' });
      this._cardEls = [];
    }

    async setConfig(config) {
      if (!config || !Array.isArray(config.cards)) {
        throw new Error('solar-ai-view-card requires a "cards" list');
      }
      this._config = config;
      if (!this._helpers && window.loadCardHelpers) {
        this._helpers = await window.loadCardHelpers();
      }
      this._cardEls = config.cards.map((cardConfig) => {
        let el;
        try {
          el = this._helpers
            ? this._helpers.createCardElement(cardConfig)
            : document.createElement('hui-error-card');
          if (!this._helpers) el.setConfig({ type: 'error', error: 'Card helpers unavailable' });
        } catch (err) {
          el = document.createElement('hui-error-card');
          el.setConfig({ type: 'error', error: String(err) });
        }
        if (this._hass) el.hass = this._hass;
        return el;
      });
      this._renderShell();
    }

    set hass(hass) {
      this._hass = hass;
      this._cardEls.forEach((el) => { el.hass = hass; });
    }

    _renderShell() {
      this._root.innerHTML = `
        <style>
          :host { display: block; }
          .sa-view { max-width: 1000px; margin: 0 auto; display: flex; flex-direction: column; gap: 12px; padding: 8px 0; }
        </style>
        <div class="sa-view"></div>
      `;
      const container = this._root.querySelector('.sa-view');
      this._cardEls.forEach((el) => container.appendChild(el));
    }

    getCardSize() {
      return this._cardEls.reduce(
        (sum, el) => sum + (typeof el.getCardSize === 'function' ? (el.getCardSize() || 1) : 1),
        0,
      );
    }
  }
  try {
    customElements.define('solar-ai-view-card', SolarAiViewCard);
    console.info('Solar AI: registered <solar-ai-view-card>');
  } catch (err) {
    console.error('Solar AI: failed to register <solar-ai-view-card>', err);
  }

  // ---------------------------------------------------------- card picker

  window.customCards = window.customCards || [];
  window.customCards.push(
    { type: 'solar-ai-status-card', name: 'Solar AI Status', description: 'Energy flow, mode, and price hero card.' },
    { type: 'solar-ai-mode-picker-card', name: 'Solar AI Mode Picker', description: 'EV charge-mode selector.' },
    { type: 'solar-ai-chart-card', name: 'Solar AI Chart', description: 'Self-contained price/solar/savings chart.' },
    { type: 'solar-ai-grid-card', name: 'Solar AI Hour Grid', description: '24-hour toggle/heatmap/timeline grid.' },
    { type: 'solar-ai-price-card', name: 'Solar AI Prices', description: 'Next 24 hours of buy and sell prices as bars, with plan marks.' },
    { type: 'solar-ai-period-card', name: 'Solar AI Period', description: 'Bought, sold and battery trades for a chosen period.' },
    { type: 'solar-ai-log-card', name: 'Solar AI Log', description: 'A logged list shown as a table.' },
    { type: 'solar-ai-view-card', name: 'Solar AI View Stack', description: 'Width-capped, centered stack of any cards.' },
    { type: 'solar-ai-nav-card', name: 'Solar AI Nav', description: 'Button row that navigates between views.' },
    { type: 'solar-ai-entities-card', name: 'Solar AI Entities', description: 'Entity list with colored icon badges.' },
    { type: 'solar-ai-charge-button-card', name: 'Solar AI Charge Button', description: 'Start or stop a manual grid charge.' },
  );
})();
