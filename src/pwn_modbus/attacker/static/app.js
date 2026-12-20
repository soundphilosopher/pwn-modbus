// The attacker terminal. Stage 1 (recon) is pure theater; the framework stage's
// `run`/`path` stream real pwn-attacker output over a WebSocket to /run.

const screenEl = document.getElementById("screen");
const promptEl = document.getElementById("prompt");
const cmdEl = document.getElementById("cmd");
const hidden = document.getElementById("hidden");

const RECON_PROMPT = "root@pwnbox:~#";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ANSI = /\x1b\[[0-9;]*m/g;

const state = {
  stage: "recon", // "recon" | "framework"
  target: null, // exposed IP once pwn-modbus launches
  history: [],
  hist: -1,
  buffer: "",
  busy: false,
  devices: null, // {exposed_ip, devices:[...], aliases:{}}
  commands: null,
};

const BANNER = String.raw`
       ____ _      ______ ___  ____  ____ _  ____ _____
      / __ \ | /| / / __ \__ \/ __ \/ __ \ |/ /\ \/ / /
     / /_/ / |/ |/ / / / / / / / / / / / /   /  >  </_/
    / .___/|__/|__/_/ /_/ /_/_/ /_/_____/_/|_| /_/\_(_)
   /_/        m o d b u s   ·   a t t a c k   c o n s o l e
`;

// ---- output ---------------------------------------------------------------
function el(text, cls) {
  const d = document.createElement("div");
  d.className = "line" + (cls ? " " + cls : "");
  d.textContent = text;
  screenEl.appendChild(d);
  return d;
}
function scroll() {
  document.getElementById("crt").scrollTop = screenEl.scrollHeight + 9999;
}
function print(text = "", cls) {
  for (const ln of String(text).split("\n")) el(ln, cls);
  scroll();
}
async function type(lines, { delay = 60, cls } = {}) {
  for (const ln of lines) {
    print(ln, cls);
    await sleep(delay);
  }
}
async function dots(label, { steps = 12, cls = "dim", done = "done" } = {}) {
  const d = el(label, cls);
  for (let i = 0; i < steps; i++) {
    d.textContent += ".";
    scroll();
    await sleep(45);
  }
  d.textContent += " " + done;
  scroll();
}

function banner() {
  print(BANNER, "banner");
  print("pwnbox 6.6.6  ·  kernel 4.0.1-kali  ·  the only authorized target is this lab", "dim");
  print("type `help` for the recon toolkit, or `pwn-modbus <ip>` to go loud.", "dim");
  print("");
}

function setPrompt() {
  promptEl.textContent =
    state.stage === "recon" ? RECON_PROMPT : `pwn-modbus(${state.target})>`;
}

// ---- data -----------------------------------------------------------------
async function loadData() {
  if (!state.devices) state.devices = await (await fetch("/devices")).json();
  if (!state.commands) state.commands = await (await fetch("/commands")).json();
}
function resolveDevice(tok) {
  const a = state.devices.aliases[tok] || tok;
  return state.devices.devices.find((d) => d.name === a) || null;
}

// ---- real attack streaming ------------------------------------------------
let ws = null;
let runHandlers = null;
function ensureSocket() {
  if (ws && ws.readyState === WebSocket.OPEN) return Promise.resolve(ws);
  return new Promise((resolve, reject) => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/run`);
    ws.onopen = () => resolve(ws);
    ws.onerror = () => reject(new Error("socket error"));
    ws.onclose = () => {
      ws = null;
    };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (!runHandlers) return;
      if (msg.type === "start") print("$ " + msg.argv.join(" "), "dim");
      else if (msg.type === "line") print(msg.text.replace(ANSI, ""));
      else if (msg.type === "error") {
        print("[!] " + msg.text, "red");
        runHandlers.resolve(null);
      } else if (msg.type === "end") {
        if (msg.code !== 0) print(`[exit ${msg.code}]`, "red");
        runHandlers.resolve(msg.code);
      }
    };
  });
}
async function runScenario(deviceName, scenario, extra = []) {
  let sock;
  try {
    sock = await ensureSocket();
  } catch {
    print("[!] cannot reach the attacker backend.", "red");
    return null;
  }
  return new Promise((resolve) => {
    runHandlers = { resolve };
    sock.send(JSON.stringify({ device: deviceName, scenario, extra }));
  }).finally(() => {
    runHandlers = null;
  });
}

// ---- recon theater --------------------------------------------------------
async function fakeNmap(arg) {
  const ip = state.devices.exposed_ip;
  await type(
    [
      "Starting Nmap 7.94 ( https://nmap.org ) at " + new Date().toISOString(),
      `Nmap scan report for ${arg || ip}`,
      "Host is up (0.013s latency).",
      "",
      "PORT    STATE SERVICE  VERSION",
    ],
    { delay: 70 }
  );
  await dots("502/tcp open  mbap", { steps: 6, done: "Modbus/TCP (Schneider-style)" });
  await type(
    [
      "| modbus-discover:",
      "|   sid 0x1:",
      "|     Slave ID data: SunS / VoltFab Energy",
      "|_    Device identification: SunnyFab-5000 inverter",
      "",
      "Nmap done: 1 IP address (1 host up) scanned in 1.84 seconds",
      "",
    ],
    { delay: 55 }
  );
  print(`[*] port 502 is wide open on ${ip}. no auth. try: pwn-modbus ${ip}`, "amber");
}
async function fakeShodan(ip) {
  const t = ip || state.devices.exposed_ip;
  await type(
    [
      t,
      "Hostnames:   dsl-" + t.replace(/\./g, "-") + ".example.net",
      "Country:     Documentation (RFC 5737)",
      "Org:         Example Residential Broadband",
      "",
      "Ports: 502",
      "502/tcp Modbus",
      "  Unit ID 1  |  SunS marker present  |  no authentication",
      "",
    ],
    { delay: 55 }
  );
  print("[*] indexed and reachable from the open internet. this is the whole problem.", "amber");
}
async function fakePlcscan(ip) {
  const t = ip || state.devices.exposed_ip;
  await dots(`[*] plcscan ${t}`, { steps: 8, done: "" });
  await type(
    [
      `${t}:502 Modbus/TCP`,
      "  Vendor     : VoltFab Energy",
      "  Product    : SunnyFab-5000",
      "  ... and 6 more units behind the same address",
      "",
    ],
    { delay: 55 }
  );
}

async function launch(ip) {
  if (!ip) {
    print("usage: pwn-modbus <ip>   (try the IP nmap/shodan found)", "red");
    return;
  }
  state.target = ip;
  print("");
  print(`[*] pwn-modbus framework v0.7.3`, "cyan");
  print(`[*] target: ${ip}:502`, "dim");
  await dots("[+] loading exploit modules", { steps: 12, done: "7 modules" });
  await dots("[+] mapping attack surface", { steps: 10 });
  await dots("[*] probing unit ids 1..32", { steps: 10, done: "7 responders" });
  print("[+] fingerprinting devices behind the gateway:", "ok");
  for (const d of state.devices.devices) {
    print(`      ${d.ip.padEnd(14)} ${d.name.padEnd(15)} ${d.blurb.split(" — ")[0]}`, "dim");
    await sleep(80);
  }
  print(`[+] ${state.devices.devices.length} devices loaded. no authentication required.`, "ok");
  print("[!] you now own the plant. type `help`.", "amber");
  print("");
  state.stage = "framework";
  setPrompt();
}

// ---- framework commands ---------------------------------------------------
function listDevices() {
  print("devices behind " + state.target + ":", "cyan");
  for (const d of state.devices.devices) {
    print(`  ${d.name.padEnd(16)} ${d.ip.padEnd(14)} ${d.blurb}`, "dim");
  }
  print("");
  print("run an attack with:  run <device> <command>    (e.g. run ev-charger evse-overload)", "dim");
}
function listCommands() {
  let last = null;
  print("attack commands (grouped by device):", "cyan");
  for (const c of state.commands.commands) {
    if (c.device !== last) {
      print("  " + c.device + ":", "white");
      last = c.device;
    }
    print(`      ${c.scenario.padEnd(20)} ${c.blurb}`, "dim");
  }
}
function helpFramework() {
  print("pwn-modbus console — commands:", "cyan");
  print("  list devices            devices behind this target", "dim");
  print("  list commands           every attack command", "dim");
  print("  run <device> <cmd> [n]  run one attack — watch the HMI react", "dim");
  print("  path <device>           run a device's whole attack path", "dim");
  print("  banner | clear | exit", "dim");
}
function helpRecon() {
  print("recon toolkit:", "cyan");
  print("  nmap <net>              scan for exposed Modbus", "dim");
  print("  shodan host <ip>        pull the internet-wide banner", "dim");
  print("  plcscan <ip>            enumerate PLC identity", "dim");
  print("  pwn-modbus <ip>         launch the attack framework at a target", "dim");
  print("  banner | clear | help", "dim");
}

async function runPath(dev) {
  print(`━━ attack path: ${dev.name} — ${dev.blurb}`, "cyan");
  for (const scenario of dev.scenarios) {
    const kind = scenario === "recon" || scenario.endsWith("dump")
      ? "READ"
      : scenario.endsWith("restore")
      ? "RESTORE"
      : "ATTACK";
    print("");
    print(`  [${kind}] ${scenario}`, kind === "ATTACK" ? "red" : kind === "RESTORE" ? "ok" : "cyan");
    await runScenario(dev.name, scenario);
    if (kind === "ATTACK") {
      print("  … watch the HMI, next step in 5s", "dim");
      await sleep(5000);
    }
  }
  print("");
  print(`done — ran the ${dev.name} path. restore steps included.`, "ok");
}

// ---- dispatch -------------------------------------------------------------
async function dispatch(raw) {
  const line = raw.trim();
  if (!line) return;
  state.history.push(line);
  state.hist = state.history.length;
  const [cmd, ...rest] = line.split(/\s+/);

  if (cmd === "clear") return void (screenEl.innerHTML = "");
  if (cmd === "banner") return banner();

  if (state.stage === "recon") {
    switch (cmd) {
      case "help": return helpRecon();
      case "nmap": return fakeNmap(rest.find((a) => !a.startsWith("-")));
      case "masscan": return fakeNmap(rest.find((a) => !a.startsWith("-")));
      case "shodan": return fakeShodan(rest[rest.length - 1]);
      case "plcscan": return fakePlcscan(rest[0]);
      case "pwn-modbus": return launch(rest[0]);
      default:
        return print(`${cmd}: command not found. try \`help\` or \`pwn-modbus <ip>\`.`, "red");
    }
  }

  // framework stage
  switch (cmd) {
    case "help":
      return helpFramework();
    case "exit":
      state.stage = "recon";
      state.target = null;
      setPrompt();
      return print("[*] disconnected.", "dim");
    case "list":
      if (rest[0] === "devices") return listDevices();
      if (rest[0] === "commands") return listCommands();
      return print("usage: list devices | list commands", "red");
    case "run": {
      const dev = resolveDevice(rest[0]);
      const scenario = rest[1];
      if (!dev || !scenario) return print("usage: run <device> <command>", "red");
      if (!dev.scenarios.includes(scenario)) {
        return print(`${scenario}: not a command for ${dev.name}. try \`list commands\`.`, "red");
      }
      await runScenario(dev.name, scenario, rest.slice(2));
      return;
    }
    case "path": {
      const dev = resolveDevice(rest[0]);
      if (!dev) return print("usage: path <device>   (see `list devices`)", "red");
      await runPath(dev);
      return;
    }
    default:
      return print(`${cmd}: command not found. type \`help\`.`, "red");
  }
}

// ---- input ----------------------------------------------------------------
function render() {
  cmdEl.textContent = state.buffer;
  scroll();
}
async function submit() {
  const line = state.buffer;
  print(`${promptEl.textContent} ${line}`, "cmd-echo");
  state.buffer = "";
  render();
  state.busy = true;
  try {
    await dispatch(line);
  } catch (e) {
    print("[!] " + (e && e.message ? e.message : e), "red");
  }
  state.busy = false;
}

document.addEventListener("keydown", (e) => {
  hidden.focus();
  if (state.busy) {
    e.preventDefault();
    return;
  }
  if (e.key === "Enter") {
    e.preventDefault();
    submit();
  } else if (e.key === "Backspace") {
    e.preventDefault();
    state.buffer = state.buffer.slice(0, -1);
    render();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    if (state.hist > 0) state.buffer = state.history[--state.hist] || "";
    render();
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    if (state.hist < state.history.length - 1) state.buffer = state.history[++state.hist] || "";
    else {
      state.hist = state.history.length;
      state.buffer = "";
    }
    render();
  } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    state.buffer += e.key;
    render();
  }
});
document.addEventListener("click", () => hidden.focus());

// ---- boot -----------------------------------------------------------------
(async function boot() {
  setPrompt();
  banner();
  try {
    await loadData();
  } catch {
    print("[!] backend unreachable — recon theater only until it's up.", "red");
  }
  await type(["[*] acquiring targets from passive recon feed ..."], { delay: 0, cls: "dim" });
  await sleep(300);
  print(`[+] candidate exposed host: ${state.devices ? state.devices.exposed_ip : "?.?.?.?"} (port 502)`, "amber");
  print("");
  hidden.focus();
})();
