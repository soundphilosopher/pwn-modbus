"use strict";

// --- palette (mirror of the validated dark categorical slots) ----------------
const css = getComputedStyle(document.documentElement);
const C = {
  pv: css.getPropertyValue("--series-pv").trim(),
  load: css.getPropertyValue("--series-load").trim(),
  export: css.getPropertyValue("--series-export").trim(),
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

function series(label, color) {
  return {
    label, data: [], borderColor: color, backgroundColor: fill(ctx2d, color),
    borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.25, fill: true,
  };
}

const chart = new Chart(canvas, {
  type: "line",
  data: {
    labels: [],
    datasets: [
      series("Incoming (PV)", C.pv),
      series("Used (load)", C.load),
      series("Saved (export)", C.export),
    ],
  },
  options: {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "top", labels: { boxWidth: 12, boxHeight: 12, usePointStyle: true, padding: 16 } },
      tooltip: {
        callbacks: { label: (i) => ` ${i.dataset.label}: ${Math.round(i.parsed.y)} W` },
      },
    },
    scales: {
      x: { grid: { color: C.grid }, ticks: { maxTicksLimit: 8, color: C.ink2 } },
      y: {
        beginAtZero: true, grid: { color: C.grid },
        border: { color: C.baseline },
        ticks: { color: C.ink2, callback: (v) => v + " W" },
        title: { display: true, text: "Power (W)", color: C.ink2 },
      },
    },
  },
});

function pushPoint(t) {
  const d = chart.data;
  d.labels.push(t.label);
  d.datasets[0].data.push(t.ac_power_w);
  d.datasets[1].data.push(t.load_w);
  d.datasets[2].data.push(t.exported_w);
  if (d.labels.length > MAX_POINTS) {
    d.labels.shift();
    d.datasets.forEach((s) => s.data.shift());
  }
  chart.update();
}

// --- KPIs --------------------------------------------------------------------
const el = (id) => document.getElementById(id);
const fmt = (n) => (n == null ? "—" : Math.round(n).toLocaleString());

const STATE_CLASS = {
  "MPPT (producing)": "good", "THROTTLED": "warn", "STARTING": "warn",
  "SLEEPING": "warn", "STANDBY": "warn", "SHUTTING_DOWN": "warn",
  "OFF": "crit", "FAULT": "crit",
};

function unit(id, value, u) { el(id).innerHTML = `${value}<span class="unit">${u}</span>`; }

function renderKpis(t) {
  unit("kpi-pv", fmt(t.ac_power_w), "W");
  unit("kpi-load", fmt(t.load_w), "W");
  unit("kpi-export", fmt(t.exported_w), "W");
  unit("kpi-energy", fmt(t.energy_wh), "Wh");
  el("kpi-misc").textContent = `${t.voltage_v} V · ${t.freq_hz} Hz · ${t.temp_c} °C`;

  const badge = el("kpi-state");
  badge.className = "badge " + (STATE_CLASS[t.state_name] || "");
  el("kpi-state-text").textContent = t.state_name;

  el("device-sub").textContent = `${t.manufacturer} ${t.model} · SN ${t.serial} · fw ${t.firmware}`;
}

// --- config form -------------------------------------------------------------
// A field refreshes from live telemetry only when the operator isn't editing it,
// so an attacker's Modbus write visibly appears in the panel too.
const fields = {
  "c-connected": { key: "connected", get: (t) => t.connected, set: (e, v) => (e.checked = v), read: (e) => e.checked },
  "c-limit-ena": { key: "power_limit_enabled", get: (t) => t.power_limit_enabled, set: (e, v) => (e.checked = v), read: (e) => e.checked },
  "c-limit-pct": { key: "power_limit_pct", get: (t) => t.power_limit_pct, set: (e, v) => (e.value = v), read: (e) => Number(e.value) },
  "c-vmax": { key: "trip_vmax_v", get: (t) => t.trip_vmax_v, set: (e, v) => (e.value = v), read: (e) => Number(e.value) },
  "c-vmin": { key: "trip_vmin_v", get: (t) => t.trip_vmin_v, set: (e, v) => (e.value = v), read: (e) => Number(e.value) },
  "c-hzmax": { key: "trip_hzmax_hz", get: (t) => t.trip_hzmax_hz, set: (e, v) => (e.value = v), read: (e) => Number(e.value) },
  "c-wmax": { key: "max_power_w", get: (t) => t.max_power_w, set: (e, v) => (e.value = v), read: (e) => Number(e.value) },
};
const dirty = new Set();

function toast(msg, cls = "") {
  const node = el("toast");
  node.className = "toast " + cls;
  node.textContent = msg;
}

async function sendConfig(payload, ids) {
  toast("sending…");
  try {
    const r = await fetch("/config", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await r.json();
    if (r.ok) {
      toast("sent to PLC ✓", "ok");
      (ids || Object.keys(fields)).forEach((id) => dirty.delete(id));
    } else {
      toast("error: " + JSON.stringify(body), "err");
    }
  } catch (e) {
    toast("request failed: " + e, "err");
  }
}

for (const [id, f] of Object.entries(fields)) {
  const node = el(id);
  // Live slider readout while dragging.
  node.addEventListener("input", () => {
    dirty.add(id);
    if (id === "c-limit-pct") el("c-limit-val").textContent = node.value;
  });
  // Push to the PLC the moment the control settles: a toggle flip, a slider
  // release, or a number field committed with Enter/blur.
  node.addEventListener("change", () => {
    dirty.add(id);
    sendConfig({ [f.key]: f.read(node) }, [id]);
  });
}

function syncForm(t) {
  for (const [id, f] of Object.entries(fields)) {
    const node = el(id);
    if (dirty.has(id) || document.activeElement === node) continue;
    f.set(node, f.get(t));
  }
  if (!dirty.has("c-limit-pct")) el("c-limit-val").textContent = Math.round(t.power_limit_pct);
}

// "Resend all" pushes every control at once (controls already send on change).
el("apply").addEventListener("click", () => {
  const payload = {};
  for (const [id, f] of Object.entries(fields)) payload[f.key] = f.read(el(id));
  sendConfig(payload);
});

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
    t.label = new Date().toLocaleTimeString();
    renderKpis(t);
    pushPoint(t);
    if (!formInit) { for (const [id, f] of Object.entries(fields)) f.set(el(id), f.get(t)); el("c-limit-val").textContent = Math.round(t.power_limit_pct); formInit = true; }
    else syncForm(t);
  };
  sock.onclose = () => { setLink(false, "reconnecting…"); setTimeout(connect, 1500); };
  sock.onerror = () => sock.close();
}
connect();
