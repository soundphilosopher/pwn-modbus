# pwn-modbus

**A hands-on lab that shows why you must never expose Modbus to the internet.**

Modbus/TCP — the protocol that still runs much of the world's industrial equipment, including solar inverters *and residential heat pumps* — has **no authentication, no authorization, and no encryption**.
Anyone who can open a TCP connection to port `502` can read every sensor and *write every setpoint*.
This project makes that real: a simulated **smart home** — a solar-inverter PLC, a heat-pump PLC and a grid-meter PLC, linked by an SG Ready PV-surplus energy manager — a proper control dashboard (HMI), an ICS gateway between them, and an attacker that turns the heating off in winter, poisons the hot-water tank, falsifies the meter to hijack the energy manager, and corrupts safety settings **while you watch the HMI react in real time**.

> ⚠️ **Scope & ethics.** Everything here is *simulated* and runs on your own machine /
> a local Docker network. The included attacker tools exist to demonstrate the risk
> against **this lab's own PLC**. Pointing them at any device you do not own and have
> explicit permission to test is illegal. Don't. See [**SECURITY.md**](SECURITY.md)
> for the full scope, ethics and responsible-disclosure policy.

![The pwn-modbus smart-home HMI: a left navigation (Devices, Monitoring, Device Configuration) beside the Devices home — energy tiles on top and a live status card for every connected device (solar inverter, heat pump, ventilation, water pump, grid meter, backup power (UPS) and EV charger) below](docs/assets/hmi.png)

*The operator HMI — a left navigation splits it into **Devices** (the home overview shown here: energy tiles and a live status card per device), **Monitoring** (the home power-flow graph plus each device's readouts and gauges) and **Device Configuration** (every device's controls, which write straight through to the PLCs over Modbus). The same unauthenticated registers are driven by the energy manager — and by anyone else who can reach the wire.*

> 📖 **Going deeper?** The [**handbook**](https://github.com/soundphilosopher/pwn-modbus/wiki)
> (project wiki) covers OT/ICS in the private & small-vendor sector: architecture, attack
> surface, threat model, a deep dive on each attack, mitigations, and a categorized
> [glossary](https://github.com/soundphilosopher/pwn-modbus/wiki/glossary) and
> [link gallery](https://github.com/soundphilosopher/pwn-modbus/wiki/links).

---

## What's inside

| Component | What it is | Tech |
| --- | --- | --- |
| **Solar PLC** | A fake solar inverter: a Modbus/TCP server exposing a realistic **SunSpec** register map, driven by a solar-day physics simulation. No auth, by design. | `pymodbus` |
| **Heat-pump PLC** | A fake air-to-water heat pump: a Modbus/TCP server with a vendor-style register map (flow/return/DHW/room temps, compressor, COP, **SG Ready**, frost & Legionella protection), driven by a thermal simulation. | `pymodbus` |
| **Energy meter PLC** | A fake grid-connection meter: a Modbus/TCP server with a vendor-style map (per-phase voltage, frequency, signed import/export power, energy totals) and a writable **CT ratio / offset** calibration — the classic metering attack surface. | `pymodbus` |
| **MVHR PLC** | A fake ventilation unit (mechanical ventilation with heat recovery): supply/extract/outdoor/exhaust temps, indoor **CO₂** and humidity, fan speeds, heat-recovery %, summer bypass and filter status, with writable fan level, mode, CO₂ target and exchanger frost protection. | `pymodbus` |
| **VFD PLC** | A fake variable-frequency drive on a pressure-boost water pump: output frequency, motor speed/current/power, delivered **pressure** and flow, DC-bus and motor temperature, with a writable pressure/frequency setpoint, frequency ceiling and anti-short-cycle minimum run time — driven by a pump affinity-law model. | `pymodbus` |
| **UPS PLC** | A fake uninterruptible power supply: input/output voltage and frequency, **load** and **battery** percentage, battery voltage/temperature, estimated runtime and operating status, with a writable output relay, charger, audible alarm and battery self-test — driven by a charge/discharge model. | `pymodbus` |
| **EV charger PLC** | A fake EVSE wallbox: per-phase voltage, charging **current** and power, session/lifetime energy, vehicle state-of-charge, connector temperature and charger state, with a writable charge-enable, **current limit**, cable rating, phase mode and **dynamic load management** toggle — driven by a charging model where defeating load management overloads the supply and trips the breaker. | `pymodbus` |
| **Gateway (ICS)** | Polls every PLC over Modbus, decodes them into clean JSON with a combined home-energy summary, translates config back into Modbus writes, runs the **home-energy manager (HEMS)** that drives SG Ready from the meter's PV surplus, and cross-checks the meter against the inverter to flag tampering. | `FastAPI` |
| **HMI** | A dark SCADA-style web dashboard: live home power-flow graph, solar-inverter, heat-pump, ventilation, water-pump, UPS and EV-charger panels with controls, gauges for the key safety metrics, and a grid-meter panel with a tamper warning. | `FastAPI` + WebSocket + `Chart.js` |
| **Attacker** | A CLI of unauthenticated Modbus attacks against every PLC: recon, full read, kill-switch/throttle/over-voltage (solar), freeze/scald/Legionella/disable-protection/compressor-abuse (heat pump), meter spoof/overbill/blackout that falsify readings and hijack the HEMS, ventilation stop/overspeed/frost-off, water-pump overpressure/short-cycle/stop, UPS kill/drain/silence, and EV-charger overload/throttle/stop — plus a browser **attacker terminal** (a hacker-console UI with fake recon theater) that fires the same scenarios and streams their output live. | `pwntools` + `pymodbus` + `FastAPI` |

### Architecture

```mermaid
flowchart LR
    Browser["Your browser"]

    subgraph field [field_net - internal and isolated]
        PLC["Solar inverter PLC<br/>SunSpec · Modbus/TCP :502"]
        HP["Heat pump PLC<br/>SG Ready · Modbus/TCP :502"]
        MT["Energy meter PLC<br/>CT ratio · Modbus/TCP :502"]
        MV["MVHR PLC<br/>CO2 · Modbus/TCP :502"]
        VF["VFD pump PLC<br/>pressure · Modbus/TCP :502"]
        UP["UPS PLC<br/>battery · Modbus/TCP :502"]
        EV["EV charger PLC<br/>current limit · Modbus/TCP :502"]
    end

    GW["Gateway / ICS<br/>+ energy manager (HEMS)<br/>:8001"]

    subgraph control [control_net]
        HMI["Smart-home HMI<br/>:8000"]
    end

    subgraph exposed [exposed_net]
        ATT[Attacker]
    end

    PLC <-->|Modbus/TCP| GW
    HP <-->|Modbus/TCP| GW
    MT <-->|Modbus/TCP| GW
    MV <-->|Modbus/TCP| GW
    VF <-->|Modbus/TCP| GW
    UP <-->|Modbus/TCP| GW
    EV <-->|Modbus/TCP| GW
    GW <-->|REST / WebSocket| HMI
    Browser --> HMI
    ATT -. "Modbus/TCP, no auth (exposed overlay only)" .-> PLC
    ATT -. "no auth (exposed overlay only)" .-> HP
    ATT -. "no auth (exposed overlay only)" .-> MT
    ATT -. "no auth (exposed overlay only)" .-> MV
    ATT -. "no auth (exposed overlay only)" .-> VF
    ATT -. "no auth (exposed overlay only)" .-> UP
    ATT -. "no auth (exposed overlay only)" .-> EV

    linkStyle 9,10,11,12,13,14,15 stroke:#dc3c3d,stroke-width:2px
```

The gateway is the only component on both `field_net` and `control_net`, so in the secure topology it is the sole path to the PLCs.
The red dashed arrows are the dangerous shortcut the `docker-compose.exposed.yml` overlay opens up — putting each PLC's unauthenticated Modbus port within the attacker's reach.

### Why SunSpec?

To keep the demo honest, the PLC is modeled on **[SunSpec Modbus](https://sunspec.org/)**, the actual industry standard real inverters (SMA, Fronius, SolarEdge, Huawei) use.
The register map implements:

- the `"SunS"` identity marker at register `40001`,
- **Model 1** (Common block): manufacturer / model / serial,
- **Model 103** (three-phase inverter): AC power, currents, per-phase voltages,
  frequency, lifetime energy, DC side, temperatures, operating state — with SunSpec
  **scale factors**,
- **Model 123** (immediate controls): connect/disconnect and power-limit %,
- a small vendor block for safety trip points and a site meter.

A real SunSpec scanner would fingerprint this device exactly the way the `recon` attack does.

### Heat pump & SG Ready

Residential heat pumps are overwhelmingly Modbus-controlled (Stiebel Eltron, Dimplex, NIBE, Daikin Altherma and others).
There is no single cross-vendor register standard, but the maps are very similar — temperatures and setpoints as scaled 16-bit integers, an operating mode, compressor state, electrical/thermal power — so the heat-pump PLC here models a plausible vendor map: outdoor/flow/return/hot-water/room temperatures, compressor state and speed, power and COP, plus writable controls for on/off, mode, room/flow/DHW setpoints, and the **frost** and **Legionella** protections.

The one thing that *is* standardized is **[SG Ready](https://www.gridx.ai/knowledge/sg-ready)**
(Smart Grid Ready): two binary inputs encode four states —

| SG1 | SG2 | State | Meaning |
| --- | --- | --- | --- |
| 1 | 0 | **blocked** | utility lock-out; compressor held off |
| 0 | 0 | **normal** | ordinary thermostat control |
| 0 | 1 | **encouraged** | surplus available — raise targets, soak it into the tank |
| 1 | 1 | **ordered** | forced run at maximum |

The gateway runs a small **home-energy manager (HEMS)**: when solar generation exceeds the house's load by more than a threshold, it writes SG Ready = *encouraged* so the heat pump stores the surplus as hot water; otherwise it falls back to *normal*.
(It backs off if something external has forced *blocked* or *ordered*, so an attacker's or operator's override stays put.)
The HMI shows this live — and because SG Ready sits on the same unauthenticated registers as everything else, the attacker can hijack it too.

### Energy meter & attacking the automation

The most interesting target isn't an actuator — it's the **sensor the automation trusts**.
A grid-connection energy meter (Eastron, Carlo Gavazzi, Schneider, ...) reports the net power at the house's connection point over Modbus, and the HEMS reads it to decide when there's PV surplus.
Meters also expose a **writable CT ratio / calibration**, which is the classic real-world meter attack: you don't race the live reading, you corrupt the calibration once and *every* reading is wrong from then on.

So the attacker skips the heat pump entirely and lies to the meter:

- `meter-spoof` writes a large negative offset so the meter invents export that doesn't
  exist → the HEMS "sees" surplus and pushes the heat pump into SG Ready *encouraged*,
  heating the hot-water tank on fake data, even at night;
- `meter-overbill` corrupts the CT ratio so energy totals are systematically wrong
  (metering fraud);
- `meter-blackout` zeroes the CT ratio so real export is hidden and surplus is wasted.

This is a one-device lie that moves a *different* device — a compact illustration of why unauthenticated sensors are as dangerous as unauthenticated actuators.
The gateway does cross-check the meter against the inverter and the HMI shows a **tamper warning** when they disagree, so the lie is at least *observable* — but the naive HEMS still acts on it, which is the point: detection isn't mitigation if nothing is wired to stop on it.

### Ventilation (MVHR)

Comfort ventilation is a safety system too. The heat-recovery unit (Zehnder, Helios, Vallox, Brink, ...) balances indoor air: it tracks **CO₂** and runs the fans to keep it down, while a heat exchanger recovers warmth from the stale air it throws out.
The HMI shows the live CO₂ on a gauge and the air temperatures across the exchanger.

Over unauthenticated Modbus the attacker can:

- `mvhr-stop` — switch the fans off, so indoor CO₂ climbs into the headache/drowsiness range (the gauge walks from green into red, and a `CO2_HIGH` flag raises);
- `mvhr-overspeed` — peg the fans past their rating (`FAN_OVERSPEED`): noise, wear, and in winter the extra airflow throws away heat;
- `mvhr-frost-off` — disable the exchanger's frost protection, so in a cold snap the core ices up, heat recovery collapses and airflow blocks (`FROST_RISK`).

### Water pump (VFD)

Pressure-boost sets, circulation pumps and borehole pumps run on **variable-frequency drives** (Grundfos, Wilo, Danfoss, ...) that are overwhelmingly Modbus-controlled.
The drive holds a pressure setpoint by varying the motor frequency; it protects the motor with a frequency ceiling and a minimum run time (anti-short-cycle).
The HMI shows delivered pressure on a gauge alongside frequency, flow and motor current.

Over unauthenticated Modbus the attacker can:

- `vfd-overpressure` — lift the frequency ceiling past the motor's rating and force full speed, dead-heading the pump against a closed system: pressure climbs past the relief point (the gauge goes red, `OVERPRESSURE`/`DEADHEAD` raise) — real plumbing bursts;
- `vfd-shortcycle` — zero the minimum run time, so the pressure controller hammers the motor on and off (`SHORT_CYCLE`): the drive and motor wear out fast;
- `vfd-stop` — stop the pump outright, cutting the water supply.

### Backup power (UPS)

The UPS is what keeps the home network, the NVR, a small server and the heating controls alive through a power cut — and rack and building units (APC, Eaton, Riello, Vertiv) are routinely managed over Modbus. The HMI shows battery charge and load on gauges, the operating status, and the estimated runtime.

Over unauthenticated Modbus the attacker can:

- `ups-kill` — open the output relay, cutting power to everything behind the UPS *immediately*, mains or no mains (`OUTPUT_OFF`);
- `ups-drain` — disable the charger and hold a battery self-test, so the UPS runs the load off its battery and never refills it (`ON_BATTERY`/`CHARGER_OFF` → `LOW_BATTERY`): the battery empties and the *next* real outage drops the load with no warning;
- `ups-silence` — mute the audible alarm, so the on-battery and low-battery conditions above make no sound to anyone standing by the rack.

### EV charger (EVSE)

Home EV chargers (KEBA, go-e, Alfen, ABB, Wallbox, Mennekes, ...) are managed over Modbus/TCP on the local network — OCPP is the cloud side, Modbus is how a home-energy manager talks to the box on the LAN. The one control that matters most is the **charging current limit** in amps: the energy manager raises and lowers it to do **dynamic load management (DLM)**, keeping the car's draw under the main fuse (and soaking up PV surplus). The box trusts that number completely.

Over unauthenticated Modbus the attacker can:

- `evse-overload` — switch DLM off and lift the current limit to the cable's rating, so the box draws past the connection's budget (`OVERLOAD` / `DLM_DEFEATED`); sustained, the upstream breaker trips (`BREAKER_TRIP` → `FAULT`) and charging — and whatever shares that circuit — drops;
- `evse-throttle` — pin the limit to the 6 A minimum, so the car charges at a trickle and is nowhere near full when it's needed;
- `evse-stop` — clear the charge enable, so the car silently never charges at all.

This is the same lesson as the heat pump and the pump drive, on a device that routinely moves 11–22 kW: a writable setpoint with no identity on the wire is a setpoint anyone can move.

---

## Requirements

- **Docker + Docker Compose** for the recommended quickstart.
- For the local (no-Docker) path: **Python ≥ 3.11** and [uv](https://docs.astral.sh/uv/).

---

## Quickstart (Docker — recommended)

This is the best way to *see the point*, because the networks are segmented the way a real plant should be.

### 1. The secure way (attacker is locked out)

```bash
docker compose up --build
```

Open **[http://localhost:8000](http://localhost:8000)** — you'll see live power-flow graphs and the control panel. Now try to attack the PLC:

```bash
docker compose run --rm attacker pwn-attacker --host plc --port 502 recon
```

It **fails**: the PLC lives on an internal `field_net` the attacker can't route to.
This is network segmentation doing its job.

### 2. The dangerous way (Modbus exposed)

Apply the overlay, which attaches the PLC to the attacker's network and publishes port `502` — i.e. "we put Modbus on the internet":

```bash
docker compose -f docker-compose.yml -f docker-compose.exposed.yml up --build
```

Keep the HMI open at [http://localhost:8000](http://localhost:8000) and attack from the **attacker terminal** — a browser hacker console the attacker container serves at **[http://localhost:1337](http://localhost:1337)**.
**Watch the dashboard the whole time.**

Do a little recon theater, launch the "framework" against the IP it finds, then fire real attacks:

```text
root@pwnbox:~# nmap -p502 --open 198.51.100.0/24      # finds the exposed Modbus host
root@pwnbox:~# pwn-modbus 198.51.100.7                # loads the devices behind it
pwn-modbus(198.51.100.7)> list devices
pwn-modbus(198.51.100.7)> run ev-charger evse-overload  # breaker trips — watch the HMI
pwn-modbus(198.51.100.7)> run ev-charger evse-restore
pwn-modbus(198.51.100.7)> path heat-pump                # run a device's whole attack path
```

![The attacker terminal: a green-on-black hacker console showing the pwn-modbus ASCII banner, fake recon that finds the exposed host, the framework fingerprinting all seven PLCs behind the gateway, and a real evse-overload run reporting OVERLOAD / DLM_DEFEATED / BREAKER_TRIP](docs/assets/attacker.png)

The banner and recon are theater, but `run`/`path` drive the real `pwn-attacker` over Modbus, so the HMI reacts live. Without the exposed overlay the attacker can't route to the PLCs and `run` fails — the segmentation lesson, demonstrated from the browser.

Prefer to drive it by hand? The raw CLI the terminal calls is still there:

```bash
C="docker compose -f docker-compose.yml -f docker-compose.exposed.yml run --rm attacker pwn-attacker"

# Solar inverter (--host plc --port 502)
$C --host plc --port 502 recon        # fingerprints the inverter — make, model, serial, firmware
$C --host plc --port 502 dump         # reads ALL telemetry and setpoints, unauthenticated
$C --host plc --port 502 killswitch   # Conn=0 → the generation graph drops to zero
$C --host plc --port 502 cap --pct 10 # throttles output to 10% → graph flat-lines at the ceiling
$C --host plc --port 502 overvolt     # corrupts the over-voltage trip → inverter FAULTs and stops
$C --host plc --port 502 restore      # put the inverter back to safe defaults

# Heat pump (--host heatpump --port 502)
$C --host heatpump --port 502 hp-dump             # reads all heat-pump telemetry and setpoints
$C --host heatpump --port 502 freeze              # heating off in winter → room temp falls
$C --host heatpump --port 502 scald               # hot-water setpoint to 70 °C → SCALD_RISK
$C --host heatpump --port 502 legionella          # tank too cold + cycle off → LEGIONELLA_RISK
$C --host heatpump --port 502 disable-protection  # frost + Legionella protection off (silent)
$C --host heatpump --port 502 compressor-abuse    # zero the cycle dwell, force continuous max run
$C --host heatpump --port 502 hp-restore          # put the heat pump back to safe defaults

# Energy meter (--host meter --port 502) — attack the automation, not the actuator
$C --host meter --port 502 meter-dump             # reads the meter, no auth
$C --host meter --port 502 meter-spoof            # fake export → HEMS boosts the heat pump on a lie
$C --host meter --port 502 meter-overbill         # corrupt CT ratio → metering fraud
$C --host meter --port 502 meter-blackout         # report ~0 → hide real export
$C --host meter --port 502 meter-restore          # reset the meter calibration

# MVHR ventilation (--host mvhr --port 502)
$C --host mvhr --port 502 mvhr-dump               # reads the unit, no auth
$C --host mvhr --port 502 mvhr-stop               # fans off → indoor CO₂ climbs
$C --host mvhr --port 502 mvhr-overspeed          # fans past their rating → FAN_OVERSPEED
$C --host mvhr --port 502 mvhr-frost-off          # disable exchanger frost protection
$C --host mvhr --port 502 mvhr-restore            # reset to safe defaults

# VFD water pump (--host vfd --port 502)
$C --host vfd --port 502 vfd-dump                 # reads the drive, no auth
$C --host vfd --port 502 vfd-overpressure         # force max frequency → dead-head the pump
$C --host vfd --port 502 vfd-shortcycle           # zero the min run time → short-cycle the motor
$C --host vfd --port 502 vfd-stop                 # stop the pump → cut the water
$C --host vfd --port 502 vfd-restore              # reset to safe defaults

# UPS (--host ups --port 502)
$C --host ups --port 502 ups-dump                 # reads the UPS, no auth
$C --host ups --port 502 ups-kill                 # open the output relay → cut the load now
$C --host ups --port 502 ups-drain                # charger off + self-test → empty the battery
$C --host ups --port 502 ups-silence              # mute the audible alarm
$C --host ups --port 502 ups-restore              # reset to safe defaults

# EV charger (--host evcharger --port 502)
$C --host evcharger --port 502 evse-dump          # reads the charger, no auth
$C --host evcharger --port 502 evse-overload      # defeat load management → trip the breaker
$C --host evcharger --port 502 evse-throttle      # pin the limit to 6 A → car charges at a trickle
$C --host evcharger --port 502 evse-stop          # clear the enable → car never charges
$C --host evcharger --port 502 evse-restore       # reset to safe defaults
```

Every one of those took no password, no key, no exploit — just a TCP connection.

---

## Quickstart (local, no Docker)

You need [uv](https://docs.astral.sh/uv/). Run each component in its own terminal:

```bash
uv sync
uv run pwn-plc        # solar inverter on 127.0.0.1:5020
uv run pwn-heatpump   # heat pump on 127.0.0.1:5021
uv run pwn-meter      # grid meter on 127.0.0.1:5022
uv run pwn-mvhr       # ventilation on 127.0.0.1:5023
uv run pwn-vfd        # water pump on 127.0.0.1:5024
uv run pwn-ups        # UPS on 127.0.0.1:5025
uv run pwn-evcharger  # EV charger on 127.0.0.1:5026
uv run pwn-gateway    # ICS gateway on :8001
uv run pwn-hmi        # dashboard on http://localhost:8000
uv run pwn-attacker-web  # attacker terminal on http://localhost:1337
```

Then open the **attacker terminal** at [http://localhost:1337](http://localhost:1337) and drive the attacks from there (`pwn-modbus <ip>` → `run <device> <command>` → watch [http://localhost:8000](http://localhost:8000)). Locally it targets the PLCs on their `127.0.0.1` ports, so no overlay is needed.

Or run the CLI directly — the attacker defaults to the right port per scenario (`5020` for solar, `5021` for `hp-*`, `5022` for `meter-*`, `5023` for `mvhr-*`, `5024` for `vfd-*`, `5025` for `ups-*`, `5026` for `evse-*`):

```bash
uv run pwn-attacker recon           # solar
uv run pwn-attacker killswitch
uv run pwn-attacker restore

uv run pwn-attacker hp-dump         # heat pump
uv run pwn-attacker freeze
uv run pwn-attacker scald
uv run pwn-attacker hp-restore

uv run pwn-attacker meter-dump      # energy meter
uv run pwn-attacker meter-spoof     # fake export → HEMS boosts the heat pump
uv run pwn-attacker meter-restore

uv run pwn-attacker mvhr-dump       # ventilation
uv run pwn-attacker mvhr-stop       # fans off → CO₂ climbs
uv run pwn-attacker mvhr-restore

uv run pwn-attacker vfd-dump        # water pump
uv run pwn-attacker vfd-overpressure # dead-head the pump
uv run pwn-attacker vfd-restore

uv run pwn-attacker ups-dump        # UPS
uv run pwn-attacker ups-kill        # cut the protected load
uv run pwn-attacker ups-restore

uv run pwn-attacker evse-dump       # EV charger
uv run pwn-attacker evse-overload   # defeat load management → trip the breaker
uv run pwn-attacker evse-restore
```

Configuration is environment-driven; see [`.env.example`](.env.example). To use it: `uv run --env-file .env pwn-plc`.

---

## The lesson

A control system usually has three honest layers: field devices (the PLC), a gateway, and an operator HMI.
The HMI is how a human is *supposed* to change a setpoint.
The critical realization this lab delivers:

> The PLC cannot tell the difference between the HMI and the attacker. A Modbus write
> is a Modbus write. There is no identity on the wire to check.

So the moment that Modbus port is reachable from an untrusted network, the attacker has exactly the same power over the plant as the operator — and more, because they aren't bound by the HMI's input validation.
They can:

- **read everything** (telemetry, serials, configuration) — a confidentiality breach and a targeting aid,
- **stop generation** instantly (kill-switch / throttle) — an availability attack that, at fleet scale, is a grid-stability problem,
- **rewrite safety setpoints** — turning the device's *own* protections into a weapon, or disabling them entirely. On the heat pump that is not just lost generation: forcing the heating off in winter risks frozen pipes, driving the hot-water setpoint up scalds at the tap, and dropping it (or disabling the Legionella cycle) leaves the tank in the bacterial growth range — safety-of-life consequences, over the same unauthenticated wire.

### What actually protects you

- **Never expose Modbus to the internet.** Not behind a port-forward, not "just for monitoring." Check your perimeter; search engines like Shodan already index exposed `502`.
- **Segment the network.** Field devices belong on an isolated network reachable only by their gateway — exactly the `field_net` in the secure compose file.
- **Put access behind a VPN / jump host** with real authentication.
- **Make the gateway read-only** where you only need monitoring; terminate control at a component that *does* authenticate.
- **Use authenticated transports** where available (e.g. Modbus/TCP Security — TLS with client certs, per IEC/the Modbus Organization), or tunnel over mTLS.
- **Defense in depth on the device:** the PLCs here have a `SAFETY_CLAMP` flag (`SAFETY_CLAMP=1`) that makes them reject out-of-range setpoints — the heat pump, for instance, clamps the hot-water setpoint back to a safe band and restores the compressor dwell and protections. It helps — but notice it does nothing for confidentiality or the kill-switch, because the protocol itself is still unauthenticated. There is no substitute for keeping the port off hostile networks.

---

## Development

```bash
uv run pytest        # unit tests for the codec, simulation, and control/safety logic
uv run ruff check .
```

Project layout:

```text
src/pwn_modbus/
  sunspec/        # SunSpec register map + generic value codec + in-memory store
  modbus_server.py # shared Modbus datastore block + async server used by every PLC
  plc/            # solar-inverter server, solar-day simulation, control/safety policy
  heatpump/       # heat-pump server, thermal simulation, SG Ready + protection policy
  meter/          # grid-meter server + simulation (writable CT ratio / offset)
  mvhr/           # ventilation server + CO2/heat-recovery simulation + control policy
  vfd/            # water-pump VFD server + pump affinity-law simulation + control policy
  ups/            # UPS server + battery charge/discharge simulation + control policy
  evcharger/      # EV-charger (EVSE) server + charging simulation + load-management policy
  gateway/        # Modbus client for every device + FastAPI REST + the HEMS loop
  hmi/            # FastAPI + WebSocket + Chart.js smart-home dashboard (+ SVG gauges)
  attacker/       # recon (pwntools) + solar, heat-pump, meter, MVHR, VFD, UPS and EV-charger scenarios (pymodbus)
```

## License

[MIT](LICENSE) — provided for education and authorized security testing only. See the ethics note at the top.
