"use strict";

import { makeGauge } from "/static/gauge.js";

// --- palette (mirror of the validated dark categorical slots) ----------------
const css = getComputedStyle(document.documentElement);
const C = {
  pv: css.getPropertyValue("--series-pv").trim(),
  load: css.getPropertyValue("--series-load").trim(),
  export: css.getPropertyValue("--series-export").trim(),
  hp: css.getPropertyValue("--series-hp").trim(),
  ink2: css.getPropertyValue("--ink-2").trim(),
  grid: css.getPropertyValue("--grid").trim(),
  baseline: css.getPropertyValue("--baseline").trim(),
};

const MAX_POINTS = 120; // ~2 minutes at 1 Hz

// --- chart -------------------------------------------------------------------
Chart.defaults.color = C.ink2;
Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', sans-serif";

function fill(ctx, hex) {
  const g = ctx.createLinearGradient(0, 0, 0, 320);
  g.addColorStop(0, hex + "44");
  g.addColorStop(1, hex + "05");
  return g;
}

const canvas = document.getElementById("chart");
const ctx2d = canvas.getContext("2d");

function series(label, color, filled) {
  return {
    label, data: [], borderColor: color,
    backgroundColor: filled ? fill(ctx2d, color) : "transparent",
    borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.25, fill: !!filled,
  };
}

const chart = new Chart(canvas, {
  type: "line",
  data: {
    labels: [],
    datasets: [
      series("Solar generation", C.pv, true),
      series("Total load", C.load, true),
      series("Exported", C.export, false),
      series("Heat pump", C.hp, false),
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "top", labels: { boxWidth: 12, boxHeight: 12, usePointStyle: true, padding: 16 } },
      tooltip: { callbacks: { label: (i) => ` ${i.dataset.label}: ${Math.round(i.parsed.y)} W` } },
    },
    scales: {
      x: { grid: { color: C.grid }, ticks: { maxTicksLimit: 8, color: C.ink2 } },
      y: {
        beginAtZero: true, grid: { color: C.grid }, border: { color: C.baseline },
        ticks: { color: C.ink2, callback: (v) => v + " W" },
        title: { display: true, text: "Power (W)", color: C.ink2 },
      },
    },
  },
});

function pushPoint(label, home, hpW) {
  const d = chart.data;
  d.labels.push(label);
  d.datasets[0].data.push(home.pv_w);
  d.datasets[1].data.push(home.total_load_w);
  d.datasets[2].data.push(home.export_w);
  d.datasets[3].data.push(hpW);
  if (d.labels.length > MAX_POINTS) {
    d.labels.shift();
    d.datasets.forEach((s) => s.data.shift());
  }
  chart.update();
}

// --- render helpers ----------------------------------------------------------
const el = (id) => document.getElementById(id);
const fmt = (n) => (n == null ? "—" : Math.round(n).toLocaleString());
function unit(id, value, u) { el(id).innerHTML = `${value}<span class="unit">${u}</span>`; }

const SOLAR_STATE_CLASS = {
  "MPPT (producing)": "good", "THROTTLED": "warn", "STARTING": "warn",
  "SLEEPING": "warn", "STANDBY": "warn", "SHUTTING_DOWN": "warn",
  "OFF": "crit", "FAULT": "crit",
};
const COMP_CLASS = { "OFF": "", "HEATING": "good", "HOT WATER": "good", "DEFROST": "warn", "COOLING": "good" };
const SG_CLASS = { "normal": "", "encouraged": "good", "ordered": "warn", "blocked": "crit" };

function renderHome(h) {
  unit("kpi-pv", fmt(h.pv_w), "W");
  unit("kpi-house", fmt(h.house_load_w), "W");
  unit("kpi-hp", fmt(h.heatpump_w), "W");
  unit("kpi-total", fmt(h.total_load_w), "W");
  unit("kpi-export", fmt(h.export_w), "W");
  unit("kpi-self", fmt(h.self_consumption_w), "W");
}

function renderSolar(s) {
  const badge = el("kpi-state");
  badge.className = "badge " + (SOLAR_STATE_CLASS[s.state_name] || "");
  el("kpi-state-text").textContent = s.state_name;
  el("s-grid").textContent = `${s.voltage_v} V · ${s.freq_hz} Hz`;
  el("s-energy").textContent = `${fmt(s.energy_wh)} Wh`;
  el("s-temp").textContent = `${s.temp_c} °C`;
  el("solar-sub").textContent = `${s.manufacturer} ${s.model} · SN ${s.serial}`;
}

function renderHeatpump(hp) {
  if (!hp) { el("hp-sub").textContent = "offline"; return; }
  el("hp-sub").textContent = `${hp.model} · ${hp.mode_name}`;
  el("h-room").textContent = `${hp.room_c} °C`;
  el("h-flow").textContent = `${hp.flow_c} / ${hp.return_c} °C`;
  el("h-dhw").textContent = `${hp.dhw_c} °C`;
  el("h-outdoor").textContent = `${hp.outdoor_c} °C`;
  el("h-elec").textContent = `${fmt(hp.elec_w)} W`;
  el("h-cop").textContent = hp.cop.toFixed(2);

  const comp = el("h-comp");
  comp.className = "badge " + (COMP_CLASS[hp.compressor_name] || "");
  el("h-comp-text").textContent = hp.compressor_name;

  const sg = el("h-sg");
  sg.className = "badge " + (SG_CLASS[hp.sg_state_name] || "");
  el("h-sg-text").textContent = hp.sg_state_name;

  const risk = el("h-risk");
  if (hp.risks && hp.risks.length) {
    risk.hidden = false;
    risk.textContent = "⚠ " + hp.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    risk.hidden = true;
  }
}

// --- grid meter + gauge ------------------------------------------------------
const GRID_MAX = 10000;
const gridGauge = makeGauge(el("grid-gauge"), {
  min: -GRID_MAX,
  max: GRID_MAX,
  unit: "W",
  zones: [
    { from: -GRID_MAX, to: 0, color: C.export }, // exporting (good)
    { from: 0, to: GRID_MAX, color: C.load }, // importing
  ],
});

function renderMeter(m, home) {
  if (!m) { el("meter-sub").textContent = "offline"; return; }
  el("meter-sub").textContent = `${m.model} · SN ${m.serial}`;
  const p = m.p_total_w;
  const flow = p >= 0 ? "import" : "export";
  el("m-power").textContent = `${Math.abs(p).toLocaleString()} W ${flow}`;
  el("m-volt").textContent = `${m.voltage_v} V`;
  el("m-freq").textContent = `${m.freq_hz} Hz`;
  el("m-eimp").textContent = `${fmt(m.e_import_wh)} Wh`;
  el("m-eexp").textContent = `${fmt(m.e_export_wh)} Wh`;
  el("m-cal").textContent = `CT ×${m.ct_ratio.toFixed(3)} · offset ${fmt(m.offset_w)} W`;
  gridGauge.update(p, `${Math.abs(p).toLocaleString()} W ${flow}`);

  const warn = el("meter-warn");
  const implausible = home && home.meter_plausible === false;
  if (implausible || (m.risks && m.risks.length)) {
    warn.hidden = false;
    warn.textContent = implausible
      ? "⚠ meter reading disagrees with the inverter — possible tampering; the energy manager is acting on it anyway"
      : "⚠ " + m.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    warn.hidden = true;
  }
}

// --- MVHR ventilation + CO2 gauge --------------------------------------------
const co2Gauge = makeGauge(el("co2-gauge"), {
  min: 400,
  max: 2000,
  unit: "ppm",
  zones: [
    { from: 400, to: 800, color: C.export }, // fresh
    { from: 800, to: 1200, color: css.getPropertyValue("--series-hp").trim() }, // ok-ish
    { from: 1200, to: 1600, color: C.load }, // stuffy
    { from: 1600, to: 2000, color: css.getPropertyValue("--critical").trim() }, // bad
  ],
});

function renderMvhr(v) {
  if (!v) { el("v-sub").textContent = "offline"; return; }
  el("v-sub").textContent = `${v.model} · ${v.mode_name}`;
  el("v-temps").textContent = `${v.supply_c} / ${v.extract_c} °C`;
  el("v-outdoor").textContent = `${v.outdoor_c} °C`;
  el("v-recov").textContent = `${v.heat_recovery_pct} %${v.bypass_active ? " (bypass)" : ""}`;
  el("v-fan").textContent = `${v.fan_supply_rpm} rpm`;
  el("v-power").textContent = `${v.elec_w} W`;
  el("v-filter").textContent = `${v.filter_remain_pct} %`;
  co2Gauge.update(v.co2_ppm, `${v.co2_ppm} ppm CO₂`);

  const risk = el("v-risk");
  if (v.risks && v.risks.length) {
    risk.hidden = false;
    risk.textContent = "⚠ " + v.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    risk.hidden = true;
  }
}

// --- VFD water pump + pressure gauge -----------------------------------------
const pressureGauge = makeGauge(el("pressure-gauge"), {
  min: 0,
  max: 10,
  unit: "bar",
  zones: [
    { from: 0, to: 4, color: C.export }, // normal
    { from: 4, to: 6, color: css.getPropertyValue("--series-hp").trim() }, // high
    { from: 6, to: 10, color: css.getPropertyValue("--critical").trim() }, // overpressure
  ],
});
const PUMP_STATE_CLASS = { RUNNING: "good", STOPPED: "", FAULT: "crit" };

function renderVfd(p) {
  if (!p) { el("p-sub").textContent = "offline"; return; }
  el("p-sub").textContent = `${p.model} · ${p.mode_name}`;
  const badge = el("p-state");
  badge.className = "badge " + (PUMP_STATE_CLASS[p.run_state_name] || "");
  el("p-state-text").textContent = p.run_state_name;
  el("p-freq").textContent = `${p.freq_hz} Hz`;
  el("p-flow").textContent = `${p.flow_lpm} L/min`;
  el("p-current").textContent = `${p.current_a} A · ${p.elec_w} W`;
  el("p-temp").textContent = `${p.motor_temp_c} °C`;
  el("p-minrun").textContent = `${p.min_run_s} s`;
  pressureGauge.update(p.pressure_bar, `${p.pressure_bar} bar`);

  const risk = el("p-risk");
  if (p.risks && p.risks.length) {
    risk.hidden = false;
    risk.textContent = "⚠ " + p.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    risk.hidden = true;
  }
}

// --- UPS + battery/load gauges -----------------------------------------------
const CRIT = css.getPropertyValue("--critical").trim();
const WARN = css.getPropertyValue("--warning").trim();
const GOOD = css.getPropertyValue("--good").trim();
const batteryGauge = makeGauge(el("battery-gauge"), {
  min: 0,
  max: 100,
  unit: "%",
  zones: [
    { from: 0, to: 20, color: CRIT }, // critically low
    { from: 20, to: 50, color: WARN }, // low
    { from: 50, to: 100, color: GOOD }, // healthy
  ],
});
const loadGauge = makeGauge(el("load-gauge"), {
  min: 0,
  max: 120,
  unit: "%",
  zones: [
    { from: 0, to: 70, color: C.export }, // comfortable
    { from: 70, to: 90, color: WARN }, // heavy
    { from: 90, to: 120, color: CRIT }, // overload
  ],
});
const UPS_STATE_CLASS = { ONLINE: "good", ON_BATTERY: "warn", BYPASS: "warn", OUTPUT_OFF: "crit", FAULT: "crit" };

function renderUps(u) {
  if (!u) { el("u-sub").textContent = "offline"; return; }
  el("u-sub").textContent = `${u.model} · ${u.status_name}`;
  const badge = el("u-state");
  badge.className = "badge " + (UPS_STATE_CLASS[u.status_name] || "");
  el("u-state-text").textContent = u.status_name;
  el("u-runtime").textContent = u.runtime_min >= 999 ? "—" : `${u.runtime_min} min`;
  el("u-io").textContent = `${u.input_v} V in · ${u.output_v} V out`;
  el("u-battv").textContent = `${u.battery_v} V`;
  el("u-temp").textContent = `${u.battery_temp_c} °C`;
  el("u-charger").textContent = u.charger_enabled ? "charging" : "DISABLED";
  batteryGauge.update(u.battery_pct, `${u.battery_pct}% battery`);
  loadGauge.update(u.load_pct, `${u.load_pct}% load`);

  const risk = el("u-risk");
  if (u.risks && u.risks.length) {
    risk.hidden = false;
    risk.textContent = "⚠ " + u.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    risk.hidden = true;
  }
}

// --- EV charger + charging-power gauge ---------------------------------------
const evPowerGauge = makeGauge(el("ev-power-gauge"), {
  min: 0,
  max: 24000,
  unit: "W",
  zones: [
    { from: 0, to: 12000, color: C.export }, // normal charging
    { from: 12000, to: 18000, color: WARN }, // heavy
    { from: 18000, to: 24000, color: CRIT }, // over the supply budget
  ],
});
const EV_STATE_CLASS = { CHARGING: "good", CONNECTED: "", IDLE: "", SUSPENDED: "warn", FAULT: "crit" };

function renderEvcharger(e) {
  if (!e) { el("ev-sub").textContent = "offline"; return; }
  el("ev-sub").textContent = `${e.model} · ${e.state_name}`;
  const badge = el("ev-state");
  badge.className = "badge " + (EV_STATE_CLASS[e.state_name] || "");
  el("ev-state-text").textContent = e.state_name;
  el("ev-current").textContent = `${e.current_a} A · ${e.phases}-phase`;
  el("ev-soc").textContent = `${e.soc_pct} %`;
  el("ev-energy").textContent = `${fmt(e.session_wh)} Wh`;
  el("ev-temp").textContent = `${e.temp_c} °C`;
  el("ev-limit").textContent = `${e.current_limit_a} A · DLM ${e.dlm_enabled ? "on" : "OFF"}`;
  evPowerGauge.update(e.power_w, `${(e.power_w / 1000).toFixed(1)} kW`);

  const risk = el("ev-risk");
  if (e.risks && e.risks.length) {
    risk.hidden = false;
    risk.textContent = "⚠ " + e.risks.join(", ").replaceAll("_", " ").toLowerCase();
  } else {
    risk.hidden = true;
  }
}

// --- Devices home: compact per-device state cards ----------------------------
function badgeHtml(text, cls) {
  return `<span class="badge ${cls}"><span class="bdot"></span>${text}</span>`;
}
function riskText(risks) {
  return risks && risks.length ? risks.join(", ").replaceAll("_", " ").toLowerCase() : "";
}
function co2Class(ppm) {
  if (ppm < 800) return "good";
  if (ppm < 1600) return "warn";
  return "crit";
}

function card({ name, offline, badge, metric, sub, warn }) {
  if (offline) {
    return `<div class="dev-card offline"><div class="dc-head"><span class="dc-name">${name}</span>` +
      badgeHtml("offline", "") + `</div><div class="dc-sub">no telemetry</div></div>`;
  }
  return `<div class="dev-card"><div class="dc-head"><span class="dc-name">${name}</span>${badge}</div>` +
    `<div class="dc-metric">${metric}</div><div class="dc-sub">${sub}</div>` +
    (warn ? `<div class="dc-warn">⚠ ${warn}</div>` : "") + `</div>`;
}

function renderDevices(t) {
  const s = t.solar, hp = t.heatpump, m = t.meter, v = t.mvhr, p = t.vfd, u = t.ups, e = t.evcharger, home = t.home;
  const cards = [];

  cards.push(card({
    name: "Solar inverter",
    badge: badgeHtml(s.state_name, SOLAR_STATE_CLASS[s.state_name] || ""),
    metric: `${fmt(home.pv_w)}<span class="unit">W</span>`,
    sub: `${s.voltage_v} V · ${s.freq_hz} Hz`,
  }));

  cards.push(card(hp ? {
    name: "Heat pump",
    badge: badgeHtml(hp.compressor_name, COMP_CLASS[hp.compressor_name] || ""),
    metric: `${hp.room_c}<span class="unit">°C room</span>`,
    sub: `${hp.mode_name} · ${fmt(hp.elec_w)} W · COP ${hp.cop.toFixed(2)}`,
    warn: riskText(hp.risks),
  } : { name: "Heat pump", offline: true }));

  cards.push(card(v ? {
    name: "Ventilation (MVHR)",
    badge: badgeHtml(`${v.co2_ppm} ppm`, co2Class(v.co2_ppm)),
    metric: `${v.co2_ppm}<span class="unit">ppm CO₂</span>`,
    sub: `${v.mode_name} · ${v.heat_recovery_pct}% recovery`,
    warn: riskText(v.risks),
  } : { name: "Ventilation (MVHR)", offline: true }));

  cards.push(card(p ? {
    name: "Water pump (VFD)",
    badge: badgeHtml(p.run_state_name, PUMP_STATE_CLASS[p.run_state_name] || ""),
    metric: `${p.pressure_bar}<span class="unit">bar</span>`,
    sub: `${p.mode_name} · ${p.freq_hz} Hz · ${p.flow_lpm} L/min`,
    warn: riskText(p.risks),
  } : { name: "Water pump (VFD)", offline: true }));

  cards.push(card(m ? (() => {
    const flow = m.p_total_w >= 0 ? "import" : "export";
    const implausible = home && home.meter_plausible === false;
    return {
      name: "Grid meter",
      badge: badgeHtml(flow, flow === "export" ? "good" : ""),
      metric: `${Math.abs(m.p_total_w).toLocaleString()}<span class="unit">W ${flow}</span>`,
      sub: `${m.voltage_v} V · ${m.freq_hz} Hz`,
      warn: implausible ? "reading disagrees with the inverter — possible tampering" : riskText(m.risks),
    };
  })() : { name: "Grid meter", offline: true }));

  cards.push(card(u ? {
    name: "Backup power (UPS)",
    badge: badgeHtml(u.status_name, UPS_STATE_CLASS[u.status_name] || ""),
    metric: `${u.battery_pct}<span class="unit">% battery</span>`,
    sub: `${u.load_pct}% load · ${u.runtime_min >= 999 ? "—" : u.runtime_min + " min"} runtime`,
    warn: riskText(u.risks),
  } : { name: "Backup power (UPS)", offline: true }));

  cards.push(card(e ? {
    name: "EV charger",
    badge: badgeHtml(e.state_name, EV_STATE_CLASS[e.state_name] || ""),
    metric: `${(e.power_w / 1000).toFixed(1)}<span class="unit">kW</span>`,
    sub: `${e.current_a} A · ${e.soc_pct}% battery`,
    warn: riskText(e.risks),
  } : { name: "EV charger", offline: true }));

  el("device-cards").innerHTML = cards.join("");
}

// --- left navigation ---------------------------------------------------------
const VIEW_TITLES = { devices: "Devices", monitoring: "Monitoring", config: "Device Configuration" };
function showView(name) {
  for (const btn of document.querySelectorAll(".nav-item"))
    btn.classList.toggle("active", btn.dataset.view === name);
  for (const node of document.querySelectorAll(".view"))
    node.hidden = node.id !== `view-${name}`;
  el("view-title").textContent = VIEW_TITLES[name] || name;
  if (name === "monitoring") requestAnimationFrame(() => chart.resize());
}
for (const btn of document.querySelectorAll(".nav-item"))
  btn.addEventListener("click", () => showView(btn.dataset.view));

// --- config form -------------------------------------------------------------
// Each field names the device it routes to and how it maps to/from telemetry.
// A field refreshes from live telemetry only when the operator isn't editing it,
// so an attacker's Modbus write (or the energy manager's) visibly appears here too.
const CB = { set: (e, v) => (e.checked = v), read: (e) => e.checked };
const NUM = { set: (e, v) => (e.value = v), read: (e) => Number(e.value) };

const fields = {
  // Solar inverter
  "c-connected": { dev: "solar", key: "connected", get: (s) => s.connected, ...CB },
  "c-limit-ena": { dev: "solar", key: "power_limit_enabled", get: (s) => s.power_limit_enabled, ...CB },
  "c-limit-pct": { dev: "solar", key: "power_limit_pct", get: (s) => s.power_limit_pct, ...NUM },
  "c-vmax": { dev: "solar", key: "trip_vmax_v", get: (s) => s.trip_vmax_v, ...NUM },
  "c-vmin": { dev: "solar", key: "trip_vmin_v", get: (s) => s.trip_vmin_v, ...NUM },
  "c-hzmax": { dev: "solar", key: "trip_hzmax_hz", get: (s) => s.trip_hzmax_hz, ...NUM },
  "c-wmax": { dev: "solar", key: "max_power_w", get: (s) => s.max_power_w, ...NUM },
  // Heat pump
  "h-on": { dev: "heatpump", key: "on", get: (h) => h.on, ...CB },
  "h-mode": { dev: "heatpump", key: "mode", get: (h) => h.mode, set: (e, v) => (e.value = String(v)), read: (e) => Number(e.value) },
  "h-room-set": { dev: "heatpump", key: "target_room_c", get: (h) => h.target_room_c, ...NUM },
  "h-flow-set": { dev: "heatpump", key: "target_flow_c", get: (h) => h.target_flow_c, ...NUM },
  "h-dhw-set": { dev: "heatpump", key: "dhw_setpoint_c", get: (h) => h.dhw_setpoint_c, ...NUM },
  "h-frost": { dev: "heatpump", key: "frost_enabled", get: (h) => h.frost_enabled, ...CB },
  "h-legion": { dev: "heatpump", key: "legionella_enabled", get: (h) => h.legionella_enabled, ...CB },
  // MVHR ventilation
  "v-on": { dev: "mvhr", key: "on", get: (v) => v.on, ...CB },
  "v-mode": { dev: "mvhr", key: "mode", get: (v) => v.mode, set: (e, x) => (e.value = String(x)), read: (e) => Number(e.value) },
  "v-fan-level": { dev: "mvhr", key: "fan_level", get: (v) => v.fan_level, ...NUM },
  "v-co2-set": { dev: "mvhr", key: "co2_setpoint_ppm", get: (v) => v.co2_setpoint_ppm, ...NUM },
  "v-bypass": { dev: "mvhr", key: "bypass_enabled", get: (v) => v.bypass_enabled, ...CB },
  "v-frost": { dev: "mvhr", key: "frost_enabled", get: (v) => v.frost_enabled, ...CB },
  // VFD water pump
  "p-run": { dev: "vfd", key: "run", get: (p) => p.running, ...CB },
  "p-mode": { dev: "vfd", key: "mode", get: (p) => p.mode, set: (e, x) => (e.value = String(x)), read: (e) => Number(e.value) },
  "p-pset": { dev: "vfd", key: "pressure_setpoint_bar", get: (p) => p.pressure_setpoint_bar, ...NUM },
  "p-fset": { dev: "vfd", key: "freq_setpoint_hz", get: (p) => p.freq_setpoint_hz, ...NUM },
  "p-fmax": { dev: "vfd", key: "freq_max_hz", get: (p) => p.freq_max_hz, ...NUM },
  "p-minrun-set": { dev: "vfd", key: "min_run_s", get: (p) => p.min_run_s, ...NUM },
  // UPS
  "u-output": { dev: "ups", key: "output_enabled", get: (u) => u.output_enabled, ...CB },
  "u-charger-ena": { dev: "ups", key: "charger_enabled", get: (u) => u.charger_enabled, ...CB },
  "u-alarm": { dev: "ups", key: "alarm_enabled", get: (u) => u.alarm_enabled, ...CB },
  "u-selftest": { dev: "ups", key: "self_test", get: (u) => u.self_test, ...CB },
  "u-lowbatt": { dev: "ups", key: "low_batt_threshold_pct", get: (u) => u.low_batt_threshold_pct, ...NUM },
  // EV charger
  "ec-enable": { dev: "evcharger", key: "charge_enabled", get: (e) => e.enabled, ...CB },
  "ec-dlm": { dev: "evcharger", key: "dlm_enabled", get: (e) => e.dlm_enabled, ...CB },
  "ec-limit": { dev: "evcharger", key: "current_limit_a", get: (e) => e.current_limit_a, ...NUM },
  "ec-phase": { dev: "evcharger", key: "phase_mode", get: (e) => e.phase_mode, set: (el2, x) => (el2.value = String(x)), read: (el2) => Number(el2.value) },
  "ec-hwmax": { dev: "evcharger", key: "hw_max_a", get: (e) => e.hw_max_a, ...NUM },
};
const dirty = new Set();

function toast(msg, cls = "") {
  const node = el("toast");
  node.className = "toast " + cls;
  node.textContent = msg;
}

async function sendConfig(payload) {
  toast("sending…");
  try {
    const r = await fetch("/config", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await r.json();
    toast(r.ok ? "sent to PLC ✓" : "error: " + JSON.stringify(body), r.ok ? "ok" : "err");
  } catch (e) {
    toast("request failed: " + e, "err");
  }
}

for (const [id, f] of Object.entries(fields)) {
  const node = el(id);
  node.addEventListener("input", () => {
    dirty.add(id);
    if (id === "c-limit-pct") el("c-limit-val").textContent = node.value;
    if (id === "v-fan-level") el("v-fan-val").textContent = node.value;
    if (id === "ec-limit") el("ec-limit-val").textContent = node.value;
  });
  node.addEventListener("change", () => {
    dirty.add(id);
    sendConfig({ [f.dev]: { [f.key]: f.read(node) } });
    dirty.delete(id);
  });
}

// SG Ready override is two binary inputs sent together.
el("h-sg-set").addEventListener("change", (e) => {
  const [sg1, sg2] = e.target.value.split(",").map(Number);
  sendConfig({ heatpump: { sg1: !!sg1, sg2: !!sg2 } });
});

function syncForm(sources) {
  for (const [id, f] of Object.entries(fields)) {
    const node = el(id);
    if (dirty.has(id) || document.activeElement === node) continue;
    const src = sources[f.dev];
    if (!src) continue;
    const v = f.get(src);
    if (v !== undefined && v !== null) f.set(node, v);
  }
  if (sources.solar && !dirty.has("c-limit-pct"))
    el("c-limit-val").textContent = Math.round(sources.solar.power_limit_pct);
  if (sources.mvhr && !dirty.has("v-fan-level"))
    el("v-fan-val").textContent = sources.mvhr.fan_level;
  if (sources.evcharger && !dirty.has("ec-limit"))
    el("ec-limit-val").textContent = Math.round(sources.evcharger.current_limit_a);
}

// --- websocket ---------------------------------------------------------------
let formInit = false;
function setLink(ok, text) {
  el("link-dot").className = "dot " + (ok ? "ok" : "bad");
  el("link-text").textContent = text;
}

function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const sock = new WebSocket(`${proto}://${location.host}/ws`);
  sock.onmessage = (ev) => {
    const t = JSON.parse(ev.data);
    if (t.error) { setLink(false, "gateway error"); return; }
    setLink(true, "live");
    const label = new Date().toLocaleTimeString();
    const solar = t.solar, hp = t.heatpump;
    const sources = { solar, heatpump: hp, meter: t.meter, mvhr: t.mvhr, vfd: t.vfd, ups: t.ups, evcharger: t.evcharger };

    renderHome(t.home);
    renderDevices(t);
    renderSolar(solar);
    renderHeatpump(hp);
    renderMeter(t.meter, t.home);
    renderMvhr(t.mvhr);
    renderVfd(t.vfd);
    renderUps(t.ups);
    renderEvcharger(t.evcharger);
    pushPoint(label, t.home, hp ? hp.elec_w : 0);

    el("device-sub").textContent =
      `${solar.manufacturer} inverter + ${hp ? hp.model : "heat pump"} · via ICS gateway`;

    syncForm(sources);
    if (!formInit) { el("c-limit-val").textContent = Math.round(solar.power_limit_pct); formInit = true; }
  };
  sock.onclose = () => { setLink(false, "reconnecting…"); setTimeout(connect, 1500); };
  sock.onerror = () => sock.close();
}
connect();
