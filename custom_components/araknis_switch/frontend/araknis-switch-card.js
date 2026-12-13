/**
 * Araknis Networks Switch Custom Lovelace Cards
 * - custom:araknis-switch-card (single switch interactive faceplate + telemetry + settings)
 * - custom:araknis-switches-fleet-card (multi-switch fleet overview + auto-discovery)
 */

const CARD_VERSION = "1.0.0";

console.info(
  `%c ARAKNIS-SWITCH-CARD %c v${CARD_VERSION} `,
  "color: #fff; background: #0077c8; font-weight: 700; padding: 2px 6px; border-radius: 3px 0 0 3px;",
  "color: #0077c8; background: #e6f2fa; font-weight: 700; padding: 2px 6px; border-radius: 0 3px 3px 0;"
);

function findSwitchSettingsEntities(hass) {
  if (!hass || !hass.states) return [];
  return Object.keys(hass.states)
    .filter((id) => {
      if (!id.startsWith("sensor.") || !id.endsWith("_switch_settings")) return false;
      const st = hass.states[id];
      return st && st.attributes && Array.isArray(st.attributes.ports_summary);
    })
    .sort();
}

function getPrefixFromSettingsEntity(entityId) {
  return entityId.replace(/^sensor\./, "").replace(/_switch_settings$/, "");
}

function fmtNum(val, digits = 1, fallback = "—") {
  if (val === null || val === undefined || val === "unknown" || val === "unavailable" || Number.isNaN(Number(val))) {
    return fallback;
  }
  return Number(val).toFixed(digits);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

class AraknisSwitchCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._activeTab = "ports";
    this._selectedPort = null;
  }

  static getConfigElement() {
    return document.createElement("araknis-switch-card-editor");
  }

  static getStubConfig(hass) {
    const found = findSwitchSettingsEntities(hass);
    return {
      entity: found[0] || "",
      title: "",
      show_header: true,
    };
  }

  setConfig(config) {
    this._config = {
      show_header: true,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 7;
  }

  _resolveSettingsEntity() {
    if (!this._hass) return null;
    if (this._config.entity && this._hass.states[this._config.entity]) {
      return this._config.entity;
    }
    if (this._config.device_prefix) {
      const candidate = `sensor.${this._config.device_prefix}_switch_settings`;
      if (this._hass.states[candidate]) return candidate;
    }
    const all = findSwitchSettingsEntities(this._hass);
    return all[0] || null;
  }

  _state(entityId) {
    return this._hass?.states?.[entityId] || null;
  }

  _callService(domain, service, data) {
    if (!this._hass) return;
    this._hass.callService(domain, service, data);
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;

    const settingsEntityId = this._resolveSettingsEntity();
    if (!settingsEntityId) {
      this.shadowRoot.innerHTML = `
        <ha-card>
          <div style="padding:20px;color:var(--secondary-text-color);">
            <strong>Araknis Switch Card</strong><br/>
            No configured Araknis switch found. Add a switch under
            <em>Settings &rarr; Devices &amp; Services &rarr; Araknis Networks Switch</em>.
          </div>
        </ha-card>
      `;
      return;
    }

    const prefix = getPrefixFromSettingsEntity(settingsEntityId);
    const settingsSt = this._state(settingsEntityId);
    const attrs = settingsSt?.attributes || {};

    const connSt = this._state(`binary_sensor.${prefix}_connectivity`);
    const online = connSt ? connSt.state === "on" : settingsSt?.state !== "unavailable";
    const totalBwSt = this._state(`sensor.${prefix}_total_bandwidth`);
    const rxBwSt = this._state(`sensor.${prefix}_total_rx_bandwidth`);
    const txBwSt = this._state(`sensor.${prefix}_total_tx_bandwidth`);
    const poeUsageSt = this._state(`sensor.${prefix}_poe_power_usage`);
    const poeBudgetSt = this._state(`sensor.${prefix}_poe_power_budget`);
    const poeUtilSt = this._state(`sensor.${prefix}_poe_utilization`);
    const cpuSt = this._state(`sensor.${prefix}_cpu_usage`);
    const ramSt = this._state(`sensor.${prefix}_ram_usage`);
    const diskSt = this._state(`sensor.${prefix}_disk_usage`);
    const uptimeSt = this._state(`sensor.${prefix}_uptime`);
    const activePortsSt = this._state(`sensor.${prefix}_active_ports`);
    const errorsSt = this._state(`sensor.${prefix}_total_port_errors`);
    const tempSt = this._state(`sensor.${prefix}_temperature`);

    const ports = Array.isArray(attrs.ports_summary) ? attrs.ports_summary : [];
    const title =
      this._config.title ||
      (settingsSt?.attributes?.friendly_name || "").replace(/\s*Switch Settings$/i, "") ||
      attrs.hostname ||
      prefix;

    if (this._selectedPort !== null && !ports.some((p) => p.port_id === this._selectedPort)) {
      this._selectedPort = null;
    }

    const poePct = Math.min(100, Math.max(0, Number(poeUtilSt?.state || 0) || 0));
    const uptimeFormatted = uptimeSt?.attributes?.formatted || "—";

    const tabContent =
      this._activeTab === "ports"
        ? this._renderPortsTab(prefix, ports)
        : this._activeTab === "bandwidth"
        ? this._renderBandwidthTab(ports)
        : this._renderSettingsTab(attrs, {
            cpuSt,
            ramSt,
            diskSt,
            tempSt,
            uptimeFormatted,
            errorsSt,
            activePortsSt,
          });

    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; }
        ha-card {
          overflow: hidden;
          font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
        }
        .header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          padding: 14px 16px;
          background: linear-gradient(135deg, rgba(0,119,200,0.14), rgba(0,119,200,0.03));
          border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.2));
          gap: 10px;
          flex-wrap: wrap;
        }
        .title-block { display: flex; flex-direction: column; gap: 3px; }
        .title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
        .title { font-size: 1.1rem; font-weight: 600; color: var(--primary-text-color); }
        .badge {
          font-size: 0.72rem;
          font-weight: 600;
          padding: 2px 7px;
          border-radius: 999px;
          background: rgba(0,119,200,0.16);
          color: #0077c8;
        }
        .status-dot {
          width: 9px;
          height: 9px;
          border-radius: 50%;
          display: inline-block;
          background: ${online ? "#22c55e" : "#ef4444"};
          box-shadow: 0 0 6px ${online ? "#22c55e" : "#ef4444"};
        }
        .subtitle { font-size: 0.78rem; color: var(--secondary-text-color); }
        .actions { display: flex; gap: 6px; }
        .btn {
          border: 1px solid var(--divider-color, rgba(127,127,127,0.3));
          background: var(--card-background-color);
          color: var(--primary-text-color);
          padding: 5px 10px;
          border-radius: 8px;
          font-size: 0.78rem;
          font-weight: 500;
          cursor: pointer;
          transition: background 0.15s;
        }
        .btn:hover { background: var(--secondary-background-color); }
        .btn-danger { border-color: rgba(239,68,68,0.5); color: #ef4444; }
        .btn-primary { background: #0077c8; color: #fff; border-color: #0077c8; }
        .btn-on { background: rgba(34,197,94,0.16); border-color: #22c55e; color: #16a34a; }
        .btn-off { background: rgba(239,68,68,0.12); border-color: #ef4444; color: #dc2626; }

        .metrics {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(115px, 1fr));
          gap: 8px;
          padding: 12px 16px;
        }
        .metric {
          background: var(--secondary-background-color, rgba(127,127,127,0.08));
          border-radius: 10px;
          padding: 9px 11px;
        }
        .metric-label { font-size: 0.72rem; color: var(--secondary-text-color); }
        .metric-val { font-size: 1.05rem; font-weight: 700; color: var(--primary-text-color); margin-top: 2px; }
        .metric-sub { font-size: 0.7rem; color: var(--secondary-text-color); margin-top: 2px; }
        .bar-track {
          height: 5px;
          background: rgba(127,127,127,0.22);
          border-radius: 999px;
          overflow: hidden;
          margin-top: 5px;
        }
        .bar-fill {
          height: 100%;
          border-radius: 999px;
          background: linear-gradient(90deg, #0077c8, #38bdf8);
        }

        .tabs {
          display: flex;
          border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.2));
          padding: 0 16px;
          gap: 4px;
        }
        .tab {
          padding: 8px 14px;
          font-size: 0.82rem;
          font-weight: 600;
          color: var(--secondary-text-color);
          cursor: pointer;
          border-bottom: 2px solid transparent;
          background: none;
          border-top: none;
          border-left: none;
          border-right: none;
        }
        .tab.active {
          color: #0077c8;
          border-bottom-color: #0077c8;
        }

        .content { padding: 14px 16px 16px; }
        .chassis {
          background: #1a202c;
          color: #e2e8f0;
          border-radius: 10px;
          padding: 12px;
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(66px, 1fr));
          gap: 8px;
        }
        .port-tile {
          background: #2d3748;
          border: 2px solid #4a5568;
          border-radius: 8px;
          padding: 7px 5px;
          text-align: center;
          cursor: pointer;
          transition: transform 0.12s, border-color 0.15s;
          user-select: none;
        }
        .port-tile:hover { transform: translateY(-1px); border-color: #63b3ed; }
        .port-tile.selected { border-color: #38bdf8; box-shadow: 0 0 0 2px rgba(56,189,248,0.35); }
        .port-tile.disabled { opacity: 0.55; border-color: #e53e3e; }
        .port-num { font-size: 0.72rem; font-weight: 700; display: flex; justify-content: space-between; align-items: center; }
        .led { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
        .led-1g { background: #22c55e; box-shadow: 0 0 5px #22c55e; }
        .led-100m { background: #f59e0b; box-shadow: 0 0 5px #f59e0b; }
        .led-down { background: #64748b; }
        .led-disabled { background: #ef4444; }
        .port-jack {
          margin: 5px auto 4px;
          width: 30px;
          height: 20px;
          border-radius: 3px;
          background: #0f172a;
          border: 1px solid #64748b;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 0.65rem;
          color: #94a3b8;
        }
        .port-meta { font-size: 0.66rem; color: #cbd5e1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .poe-tag { color: #facc15; font-weight: 700; }

        .port-drawer {
          margin-top: 12px;
          background: var(--secondary-background-color, rgba(127,127,127,0.08));
          border-radius: 10px;
          padding: 12px;
        }
        .drawer-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          flex-wrap: wrap;
          gap: 8px;
          margin-bottom: 10px;
        }
        .drawer-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
          gap: 8px;
          font-size: 0.8rem;
          margin-bottom: 10px;
        }
        .drawer-actions { display: flex; gap: 8px; flex-wrap: wrap; }

        table { width: 100%; border-collapse: collapse; font-size: 0.8rem; }
        th, td {
          text-align: left;
          padding: 7px 6px;
          border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.16));
        }
        th { color: var(--secondary-text-color); font-weight: 600; font-size: 0.74rem; }
        .settings-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
          gap: 8px;
          font-size: 0.82rem;
        }
        .setting-row {
          background: var(--secondary-background-color, rgba(127,127,127,0.08));
          border-radius: 8px;
          padding: 8px 10px;
        }
        .setting-k { font-size: 0.72rem; color: var(--secondary-text-color); }
        .setting-v { font-weight: 600; color: var(--primary-text-color); margin-top: 2px; word-break: break-word; }
      </style>

      <ha-card>
        ${
          this._config.show_header
            ? `
          <div class="header">
            <div class="title-block">
              <div class="title-row">
                <span class="status-dot"></span>
                <span class="title">${escapeHtml(title)}</span>
                <span class="badge">${escapeHtml(attrs.model || "AN-310-SW-8")}</span>
              </div>
              <div class="subtitle">
                ${escapeHtml(attrs.ip_address || "")}
                ${attrs.firmware_version ? ` &bull; FW ${escapeHtml(attrs.firmware_version)}` : ""}
                &bull; Uptime ${escapeHtml(uptimeFormatted)}
              </div>
            </div>
            <div class="actions">
              <button class="btn" id="btn-refresh">Refresh</button>
              <button class="btn btn-danger" id="btn-reboot">Reboot</button>
            </div>
          </div>`
            : ""
        }

        <div class="metrics">
          <div class="metric">
            <div class="metric-label">Total Bandwidth</div>
            <div class="metric-val">${fmtNum(totalBwSt?.state, 2)} Mbps</div>
            <div class="metric-sub">&darr; ${fmtNum(rxBwSt?.state, 2)} / &uarr; ${fmtNum(txBwSt?.state, 2)}</div>
          </div>
          <div class="metric">
            <div class="metric-label">PoE Power</div>
            <div class="metric-val">${fmtNum(poeUsageSt?.state, 1)} W</div>
            <div class="metric-sub">of ${fmtNum(poeBudgetSt?.state, 0)} W (${fmtNum(poePct, 0)}%)</div>
            <div class="bar-track"><div class="bar-fill" style="width:${poePct}%"></div></div>
          </div>
          <div class="metric">
            <div class="metric-label">Active Ports</div>
            <div class="metric-val">${activePortsSt?.state ?? "—"} / ${ports.length}</div>
            <div class="metric-sub">PoE active: ${activePortsSt?.attributes?.poe_active_ports ?? 0}</div>
          </div>
          <div class="metric">
            <div class="metric-label">CPU / RAM / Disk</div>
            <div class="metric-val">${fmtNum(cpuSt?.state, 0)}% / ${fmtNum(ramSt?.state, 0)}%</div>
            <div class="metric-sub">Disk: ${fmtNum(diskSt?.state, 0)}%${tempSt && tempSt.state !== "unknown" && tempSt.state !== "unavailable" ? ` &bull; ${fmtNum(tempSt.state, 1)}°C` : ""}</div>
          </div>
        </div>

        <div class="tabs">
          <button class="tab ${this._activeTab === "ports" ? "active" : ""}" data-tab="ports">Ports (${ports.length})</button>
          <button class="tab ${this._activeTab === "bandwidth" ? "active" : ""}" data-tab="bandwidth">Bandwidth</button>
          <button class="tab ${this._activeTab === "settings" ? "active" : ""}" data-tab="settings">Settings &amp; Stats</button>
        </div>

        <div class="content">${tabContent}</div>
      </ha-card>
    `;

    this._bindEvents(prefix);
  }

  _renderPortsTab(prefix, ports) {
    if (!ports.length) {
      return `<div style="color:var(--secondary-text-color);font-size:0.85rem;">No ports reported yet.</div>`;
    }

    const tiles = ports
      .map((p) => {
        const ledClass = !p.admin_up
          ? "led-disabled"
          : !p.oper_up
          ? "led-down"
          : p.speed_mbps >= 1000
          ? "led-1g"
          : "led-100m";
        const poeActive = p.poe_capable && p.poe_enabled && (p.poe_status === "delivering_power" || p.poe_power_w > 0);
        const selClass = this._selectedPort === p.port_id ? "selected" : "";
        const disClass = !p.admin_up ? "disabled" : "";
        return `
          <div class="port-tile ${selClass} ${disClass}" data-port="${p.port_id}" title="${escapeHtml(p.alias || p.name)}">
            <div class="port-num">
              <span>${p.is_sfp ? "SFP" : "P"}${p.port_id}</span>
              <span class="led ${ledClass}"></span>
            </div>
            <div class="port-jack">${p.is_sfp ? "SFP" : "RJ45"}</div>
            <div class="port-meta">${p.oper_up ? (p.speed_mbps >= 1000 ? `${p.speed_mbps / 1000}G` : `${p.speed_mbps}M`) : p.admin_up ? "Down" : "Off"}</div>
            <div class="port-meta ${poeActive ? "poe-tag" : ""}">
              ${p.poe_capable ? (poeActive ? `⚡${fmtNum(p.poe_power_w, 1)}W` : p.poe_enabled ? "PoE Stby" : "PoE Off") : `${fmtNum(p.total_mbps, 1)}M`}
            </div>
          </div>
        `;
      })
      .join("");

    let drawer = `<div style="margin-top:10px;font-size:0.78rem;color:var(--secondary-text-color);">Click any port above to inspect bandwidth, toggle port state, or control PoE.</div>`;
    if (this._selectedPort !== null) {
      const p = ports.find((x) => x.port_id === this._selectedPort);
      if (p) {
        const adminEnt = `switch.${prefix}_port_${p.port_id}`;
        const poeEnt = `switch.${prefix}_port_${p.port_id}_poe`;
        const cycleEnt = `button.${prefix}_port_${p.port_id}_poe_cycle`;
        const adminOn = this._state(adminEnt)?.state === "on" || p.admin_up;
        const poeOn = this._state(poeEnt)?.state === "on" || p.poe_enabled;
        drawer = `
          <div class="port-drawer">
            <div class="drawer-header">
              <strong>Port ${p.port_id} (${escapeHtml(p.name)})${p.alias ? ` &mdash; ${escapeHtml(p.alias)}` : ""}</strong>
              <span class="badge">${p.oper_up ? `Up ${p.speed_mbps} Mbps` : p.admin_up ? "Link Down" : "Disabled"}</span>
            </div>
            <div class="drawer-grid">
              <div><strong>Rx:</strong> ${fmtNum(p.rx_mbps, 3)} Mbps</div>
              <div><strong>Tx:</strong> ${fmtNum(p.tx_mbps, 3)} Mbps</div>
              <div><strong>Total:</strong> ${fmtNum(p.total_mbps, 3)} Mbps</div>
              <div><strong>VLAN:</strong> ${p.vlan ?? "—"}</div>
              <div><strong>Errors:</strong> ${p.errors ?? 0}</div>
              <div><strong>PoE:</strong> ${p.poe_capable ? `${escapeHtml(p.poe_status)} (${fmtNum(p.poe_power_w, 1)} W)` : "N/A"}</div>
            </div>
            <div class="drawer-actions">
              <button class="btn ${adminOn ? "btn-on" : "btn-off"}" id="btn-toggle-port" data-entity="${adminEnt}" data-on="${adminOn}">
                Port: ${adminOn ? "Enabled" : "Disabled"}
              </button>
              ${
                p.poe_capable
                  ? `
                <button class="btn ${poeOn ? "btn-on" : "btn-off"}" id="btn-toggle-poe" data-entity="${poeEnt}" data-on="${poeOn}">
                  PoE: ${poeOn ? "On" : "Off"}
                </button>
                <button class="btn" id="btn-cycle-poe" data-entity="${cycleEnt}">
                  ⚡ Cycle PoE
                </button>`
                  : ""
              }
            </div>
          </div>
        `;
      }
    }

    return `<div class="chassis">${tiles}</div>${drawer}`;
  }

  _renderBandwidthTab(ports) {
    if (!ports.length) return "<div>No port bandwidth data available.</div>";
    const rows = ports
      .map(
        (p) => `
      <tr>
        <td><strong>${p.is_sfp ? "SFP" : "P"}${p.port_id}</strong> ${p.alias ? `<span style="color:var(--secondary-text-color)">(${escapeHtml(p.alias)})</span>` : ""}</td>
        <td>${p.oper_up ? `Up (${p.speed_mbps}M)` : p.admin_up ? "Down" : "Disabled"}</td>
        <td>${fmtNum(p.rx_mbps, 2)}</td>
        <td>${fmtNum(p.tx_mbps, 2)}</td>
        <td><strong>${fmtNum(p.total_mbps, 2)}</strong></td>
        <td>${p.poe_capable ? `${fmtNum(p.poe_power_w, 1)} W` : "—"}</td>
        <td>${p.errors ?? 0}</td>
      </tr>`
      )
      .join("");

    return `
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Port</th>
              <th>Status</th>
              <th>Rx (Mbps)</th>
              <th>Tx (Mbps)</th>
              <th>Total (Mbps)</th>
              <th>PoE</th>
              <th>Errors</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    `;
  }

  _renderSettingsTab(attrs, extra) {
    const vlans = Array.isArray(attrs.vlans) && attrs.vlans.length
      ? attrs.vlans.map((v) => `${v.id} (${v.name})`).join(", ")
      : "Default (VLAN 1)";

    const items = [
      ["Hostname", attrs.hostname || "—"],
      ["Model", attrs.model || "—"],
      ["Firmware", attrs.firmware_version || "—"],
      ["IP Address", attrs.ip_address || "—"],
      ["MAC Address", attrs.mac_address || "—"],
      ["Serial Number", attrs.serial_number || "—"],
      ["Protocol", `${attrs.management_protocol || "—"} ${attrs.snmp_version ? `(${attrs.snmp_version})` : ""}`],
      ["STP Mode", attrs.stp_enabled ? attrs.stp_mode || "Enabled" : "Disabled / Unknown"],
      ["Location", attrs.location || "—"],
      ["Contact", attrs.contact || "—"],
      ["PoE Budget", `${fmtNum(attrs.poe_budget_w, 0)} W`],
      ["Uptime", extra.uptimeFormatted],
      ["CPU Usage", `${fmtNum(extra.cpuSt?.state, 1)}%`],
      [
        "RAM Usage",
        `${fmtNum(extra.ramSt?.state, 1)}% (${fmtNum(extra.ramSt?.attributes?.used_mb, 0)} / ${fmtNum(extra.ramSt?.attributes?.total_mb, 0)} MB)`,
      ],
      [
        "Disk / Flash",
        `${fmtNum(extra.diskSt?.state, 1)}% (${fmtNum(extra.diskSt?.attributes?.used_mb, 0)} / ${fmtNum(extra.diskSt?.attributes?.total_mb, 0)} MB)`,
      ],
      ["Total Errors / Discards", `${extra.errorsSt?.state ?? 0} / ${extra.errorsSt?.attributes?.total_discards ?? 0}`],
      ["VLANs", vlans],
    ];

    return `
      <div class="settings-grid">
        ${items
          .map(
            ([k, v]) => `
          <div class="setting-row">
            <div class="setting-k">${escapeHtml(k)}</div>
            <div class="setting-v">${escapeHtml(v)}</div>
          </div>`
          )
          .join("")}
      </div>
    `;
  }

  _bindEvents(prefix) {
    const root = this.shadowRoot;
    root.querySelectorAll(".tab").forEach((el) => {
      el.addEventListener("click", () => {
        this._activeTab = el.dataset.tab;
        this._render();
      });
    });

    root.querySelectorAll(".port-tile").forEach((el) => {
      el.addEventListener("click", () => {
        const pid = Number(el.dataset.port);
        this._selectedPort = this._selectedPort === pid ? null : pid;
        this._render();
      });
    });

    const refreshBtn = root.getElementById("btn-refresh");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => {
        this._callService("button", "press", {
          entity_id: `button.${prefix}_refresh_telemetry`,
        });
      });
    }

    const rebootBtn = root.getElementById("btn-reboot");
    if (rebootBtn) {
      rebootBtn.addEventListener("click", () => {
        if (window.confirm("Are you sure you want to reboot this Araknis switch?")) {
          this._callService("button", "press", {
            entity_id: `button.${prefix}_reboot_switch`,
          });
        }
      });
    }

    const togglePort = root.getElementById("btn-toggle-port");
    if (togglePort) {
      togglePort.addEventListener("click", () => {
        const isOn = togglePort.dataset.on === "true";
        this._callService("switch", isOn ? "turn_off" : "turn_on", {
          entity_id: togglePort.dataset.entity,
        });
      });
    }

    const togglePoe = root.getElementById("btn-toggle-poe");
    if (togglePoe) {
      togglePoe.addEventListener("click", () => {
        const isOn = togglePoe.dataset.on === "true";
        this._callService("switch", isOn ? "turn_off" : "turn_on", {
          entity_id: togglePoe.dataset.entity,
        });
      });
    }

    const cyclePoe = root.getElementById("btn-cycle-poe");
    if (cyclePoe) {
      cyclePoe.addEventListener("click", () => {
        this._callService("button", "press", {
          entity_id: cyclePoe.dataset.entity,
        });
      });
    }
  }
}

class AraknisSwitchCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
  }

  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _fire(config) {
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const entities = findSwitchSettingsEntities(this._hass);
    const options = entities
      .map(
        (id) =>
          `<option value="${escapeHtml(id)}" ${this._config.entity === id ? "selected" : ""}>${escapeHtml(
            this._hass?.states?.[id]?.attributes?.friendly_name || id
          )}</option>`
      )
      .join("");

    this.shadowRoot.innerHTML = `
      <style>
        .form { display: flex; flex-direction: column; gap: 12px; padding: 8px 0; }
        label { display: flex; flex-direction: column; gap: 4px; font-size: 0.85rem; }
        select, input {
          padding: 8px;
          border-radius: 6px;
          border: 1px solid var(--divider-color, #ccc);
          background: var(--card-background-color);
          color: var(--primary-text-color);
        }
      </style>
      <div class="form">
        <label>
          Switch Settings Entity
          <select id="entity">
            <option value="">Auto-detect first Araknis switch</option>
            ${options}
          </select>
        </label>
        <label>
          Custom Title (Optional)
          <input id="title" type="text" value="${escapeHtml(this._config.title || "")}" placeholder="Leave blank to use switch name" />
        </label>
      </div>
    `;

    this.shadowRoot.getElementById("entity").addEventListener("change", (e) => {
      this._config = { ...this._config, entity: e.target.value };
      this._fire(this._config);
    });
    this.shadowRoot.getElementById("title").addEventListener("input", (e) => {
      this._config = { ...this._config, title: e.target.value };
      this._fire(this._config);
    });
  }
}

/**
 * Multi-switch Fleet Overview Card (auto-discovers all Araknis switches in HA)
 */
class AraknisSwitchesFleetCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._childCards = new Map();
  }

  setConfig(config) {
    this._config = { title: "Araknis Switches Fleet", ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 10;
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const entities = findSwitchSettingsEntities(this._hass);

    let onlineCount = 0;
    let totalBw = 0;
    let totalPoe = 0;
    let totalBudget = 0;
    let totalActivePorts = 0;

    for (const id of entities) {
      const prefix = getPrefixFromSettingsEntity(id);
      const conn = this._hass.states[`binary_sensor.${prefix}_connectivity`];
      if (!conn || conn.state === "on") onlineCount += 1;
      totalBw += Number(this._hass.states[`sensor.${prefix}_total_bandwidth`]?.state || 0) || 0;
      totalPoe += Number(this._hass.states[`sensor.${prefix}_poe_power_usage`]?.state || 0) || 0;
      totalBudget += Number(this._hass.states[`sensor.${prefix}_poe_power_budget`]?.state || 0) || 0;
      totalActivePorts += Number(this._hass.states[`sensor.${prefix}_active_ports`]?.state || 0) || 0;
    }

    if (!this.shadowRoot.querySelector(".fleet-root")) {
      this.shadowRoot.innerHTML = `
        <style>
          .fleet-root { display: flex; flex-direction: column; gap: 16px; }
          .fleet-summary {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 10px;
            padding: 14px 16px;
          }
          .kpi {
            background: var(--secondary-background-color, rgba(127,127,127,0.08));
            border-radius: 10px;
            padding: 10px 12px;
          }
          .kpi-l { font-size: 0.75rem; color: var(--secondary-text-color); }
          .kpi-v { font-size: 1.25rem; font-weight: 700; color: var(--primary-text-color); margin-top: 2px; }
          .cards { display: flex; flex-direction: column; gap: 16px; }
        </style>
        <div class="fleet-root">
          <ha-card>
            <div style="padding:14px 16px 0;font-size:1.15rem;font-weight:700;" id="fleet-title"></div>
            <div class="fleet-summary" id="fleet-summary"></div>
          </ha-card>
          <div class="cards" id="fleet-cards"></div>
        </div>
      `;
    }

    this.shadowRoot.getElementById("fleet-title").textContent = this._config.title || "Araknis Switches Fleet";
    this.shadowRoot.getElementById("fleet-summary").innerHTML = `
      <div class="kpi"><div class="kpi-l">Switches Online</div><div class="kpi-v">${onlineCount} / ${entities.length}</div></div>
      <div class="kpi"><div class="kpi-l">Total Fleet Bandwidth</div><div class="kpi-v">${fmtNum(totalBw, 2)} Mbps</div></div>
      <div class="kpi"><div class="kpi-l">Total PoE Draw</div><div class="kpi-v">${fmtNum(totalPoe, 1)} / ${fmtNum(totalBudget, 0)} W</div></div>
      <div class="kpi"><div class="kpi-l">Active Links</div><div class="kpi-v">${totalActivePorts}</div></div>
    `;

    const container = this.shadowRoot.getElementById("fleet-cards");
    const entitySet = new Set(entities);
    for (const [key, card] of this._childCards.entries()) {
      if (!entitySet.has(key)) {
        card.remove();
        this._childCards.delete(key);
      }
    }

    if (!entities.length) {
      container.innerHTML = `<ha-card><div style="padding:18px;color:var(--secondary-text-color);">No Araknis switches configured yet. Add one under Settings &rarr; Devices &amp; Services.</div></ha-card>`;
      return;
    }

    for (const id of entities) {
      let card = this._childCards.get(id);
      if (!card) {
        card = document.createElement("araknis-switch-card");
        card.setConfig({ entity: id });
        this._childCards.set(id, card);
        container.appendChild(card);
      }
      card.hass = this._hass;
    }
  }
}

if (!customElements.get("araknis-switch-card")) {
  customElements.define("araknis-switch-card", AraknisSwitchCard);
}
if (!customElements.get("araknis-switch-card-editor")) {
  customElements.define("araknis-switch-card-editor", AraknisSwitchCardEditor);
}
if (!customElements.get("araknis-switches-fleet-card")) {
  customElements.define("araknis-switches-fleet-card", AraknisSwitchesFleetCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "araknis-switch-card")) {
  window.customCards.push(
    {
      type: "araknis-switch-card",
      name: "Araknis Switch Card",
      description: "Interactive Araknis switch faceplate with port/PoE toggles, bandwidth, power, CPU/RAM/disk, settings, and reboot.",
      preview: true,
    },
    {
      type: "araknis-switches-fleet-card",
      name: "Araknis Switches Fleet Overview",
      description: "Auto-discovers and displays all configured Araknis switches with aggregate KPIs.",
      preview: false,
    }
  );
}
