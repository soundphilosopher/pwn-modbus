# pwn-modbus

**A hands-on lab that shows why you must never expose Modbus to the internet.**

Modbus/TCP — the protocol that still runs much of the world's industrial equipment,
including solar inverters *and residential heat pumps* — has **no authentication, no
authorization, and no encryption**. Anyone who can open a TCP connection to port `502`
can read every sensor and *write every setpoint*. This project makes that real: a
simulated **smart home** — a solar-inverter PLC and a heat-pump PLC, linked by an
SG Ready PV-surplus energy manager — a proper control dashboard (HMI), an ICS gateway
between them, and an attacker that turns the heating off in winter, poisons the hot-water
tank, and corrupts safety settings **while you watch the HMI react in real time**.

> ⚠️ **Scope & ethics.** Everything here is *simulated* and runs on your own machine /
> a local Docker network. The included attacker tools exist to demonstrate the risk
> against **this lab's own PLC**. Pointing them at any device you do not own and have
> explicit permission to test is illegal. Don't.

![The pwn-modbus smart-home HMI: a home power-flow graph and energy tiles on top, with solar-inverter and heat-pump panels — live readings and controls — below](docs/hmi.png)

*The operator HMI — a live home power-flow graph (solar generation, total load, export,
heat-pump draw) with solar-inverter and heat-pump panels whose controls write straight
through to the PLCs over Modbus. SG Ready here reads "encouraged" because the energy
manager is soaking PV surplus into the hot-water tank.*

---

## What's inside

| Component | What it is | Tech |
| --- | --- | --- |
| **Solar PLC** | A fake solar inverter: a Modbus/TCP server exposing a realistic **SunSpec** register map, driven by a solar-day physics simulation. No auth, by design. | `pymodbus` |
| **Heat-pump PLC** | A fake air-to-water heat pump: a Modbus/TCP server with a vendor-style register map (flow/return/DHW/room temps, compressor, COP, **SG Ready**, frost & Legionella protection), driven by a thermal simulation. | `pymodbus` |
| **Gateway (ICS)** | Polls both PLCs over Modbus, decodes them into clean JSON with a combined home-energy summary, translates config back into Modbus writes, and runs the **home-energy manager (HEMS)** that drives SG Ready from PV surplus. | `FastAPI` |
| **HMI** | A dark SCADA-style web dashboard: live home power-flow graph, plus solar-inverter and heat-pump panels with controls. | `FastAPI` + WebSocket + `Chart.js` |
| **Attacker** | A CLI of unauthenticated Modbus attacks against both PLCs: recon, full read, kill-switch/throttle/over-voltage (solar) and freeze/scald/Legionella/disable-protection/compressor-abuse (heat pump). | `pwntools` + `pymodbus` |

### Architecture

![Architecture: both PLCs sit on an isolated field_net reachable only through the gateway; the attacker on exposed_net can reach their Modbus ports only when the exposed overlay publishes them, shown as the red dashed paths](docs/architecture.svg)

```mermaid
flowchart LR
    Browser["Your browser"]

    subgraph field [field_net - internal and isolated]
        PLC["Solar inverter PLC<br/>SunSpec · Modbus/TCP :502"]
        HP["Heat pump PLC<br/>SG Ready · Modbus/TCP :502"]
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
    GW <-->|REST / WebSocket| HMI
    Browser --> HMI
    ATT -. "Modbus/TCP, no auth (exposed overlay only)" .-> PLC
    ATT -. "no auth (exposed overlay only)" .-> HP

    linkStyle 4,5 stroke:#dc3c3d,stroke-width:2px
```

The gateway is the only component on both `field_net` and `control_net`, so in the
secure topology it is the sole path to the PLCs. The red dashed arrows are the dangerous
shortcut the `docker-compose.exposed.yml` overlay opens up — putting each PLC's
unauthenticated Modbus port within the attacker's reach.

### Why SunSpec?

To keep the demo honest, the PLC is modeled on **[SunSpec Modbus](https://sunspec.org/)**,
the actual industry standard real inverters (SMA, Fronius, SolarEdge, Huawei) use. The
register map implements:

- the `"SunS"` identity marker at register `40001`,
- **Model 1** (Common block): manufacturer / model / serial,
- **Model 103** (three-phase inverter): AC power, currents, per-phase voltages,
  frequency, lifetime energy, DC side, temperatures, operating state — with SunSpec
  **scale factors**,
- **Model 123** (immediate controls): connect/disconnect and power-limit %,
- a small vendor block for safety trip points and a site meter.

A real SunSpec scanner would fingerprint this device exactly the way the `recon`
attack does.

### Heat pump & SG Ready

Residential heat pumps are overwhelmingly Modbus-controlled (Stiebel Eltron, Dimplex,
NIBE, Daikin Altherma and others). There is no single cross-vendor register standard, but
the maps are very similar — temperatures and setpoints as scaled 16-bit integers, an
operating mode, compressor state, electrical/thermal power — so the heat-pump PLC here
models a plausible vendor map: outdoor/flow/return/hot-water/room temperatures, compressor
state and speed, power and COP, plus writable controls for on/off, mode, room/flow/DHW
setpoints, and the **frost** and **Legionella** protections.

The one thing that *is* standardized is **[SG Ready](https://www.gridx.ai/knowledge/sg-ready)**
(Smart Grid Ready): two binary inputs encode four states —

| SG1 | SG2 | State | Meaning |
| --- | --- | --- | --- |
| 1 | 0 | **blocked** | utility lock-out; compressor held off |
| 0 | 0 | **normal** | ordinary thermostat control |
| 0 | 1 | **encouraged** | surplus available — raise targets, soak it into the tank |
| 1 | 1 | **ordered** | forced run at maximum |

The gateway runs a small **home-energy manager (HEMS)**: when solar generation exceeds the
house's load by more than a threshold, it writes SG Ready = *encouraged* so the heat pump
stores the surplus as hot water; otherwise it falls back to *normal*. (It backs off if
something external has forced *blocked* or *ordered*, so an attacker's or operator's
override stays put.) The HMI shows this live — and because SG Ready sits on the same
unauthenticated registers as everything else, the attacker can hijack it too.

---

## Requirements

- **Docker + Docker Compose** for the recommended quickstart.
- For the local (no-Docker) path: **Python ≥ 3.11** and [uv](https://docs.astral.sh/uv/).

---

## Quickstart (Docker — recommended)

This is the best way to *see the point*, because the networks are segmented the way a
real plant should be.

### 1. The secure way (attacker is locked out)

```bash
docker compose up --build
```

Open **[http://localhost:8000](http://localhost:8000)** — you'll see live power-flow graphs and the control
panel. Now try to attack the PLC:

```bash
docker compose run --rm attacker pwn-attacker --host plc --port 502 recon
```

It **fails**: the PLC lives on an internal `field_net` the attacker can't route to.
This is network segmentation doing its job.

### 2. The dangerous way (Modbus exposed)

Apply the overlay, which attaches the PLC to the attacker's network and publishes
port `502` — i.e. "we put Modbus on the internet":

```bash
docker compose -f docker-compose.yml -f docker-compose.exposed.yml up --build
```

Keep the HMI open at [http://localhost:8000](http://localhost:8000) and, in another terminal, run the attacks.
**Watch the dashboard the whole time.**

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
```

Every one of those took no password, no key, no exploit — just a TCP connection.

---

## Quickstart (local, no Docker)

You need [uv](https://docs.astral.sh/uv/). Run each component in its own terminal:

```bash
uv sync
uv run pwn-plc        # solar inverter on 127.0.0.1:5020
uv run pwn-heatpump   # heat pump on 127.0.0.1:5021
uv run pwn-gateway    # ICS gateway on :8001
uv run pwn-hmi        # dashboard on http://localhost:8000
```

Then attack the (locally exposed) PLCs — the attacker defaults to the right port per
scenario (`5020` for solar, `5021` for the `hp-*`/heat-pump scenarios):

```bash
uv run pwn-attacker recon           # solar
uv run pwn-attacker killswitch
uv run pwn-attacker restore

uv run pwn-attacker hp-dump         # heat pump
uv run pwn-attacker freeze
uv run pwn-attacker scald
uv run pwn-attacker hp-restore
```

Configuration is environment-driven; see [`.env.example`](.env.example). To use it:
`uv run --env-file .env pwn-plc`.

---

## The lesson

A control system usually has three honest layers: field devices (the PLC), a gateway,
and an operator HMI. The HMI is how a human is *supposed* to change a setpoint. The
critical realization this lab delivers:

> The PLC cannot tell the difference between the HMI and the attacker. A Modbus write
> is a Modbus write. There is no identity on the wire to check.

So the moment that Modbus port is reachable from an untrusted network, the attacker has
exactly the same power over the plant as the operator — and more, because they aren't
bound by the HMI's input validation. They can:

- **read everything** (telemetry, serials, configuration) — a confidentiality breach
  and a targeting aid,
- **stop generation** instantly (kill-switch / throttle) — an availability attack that,
  at fleet scale, is a grid-stability problem,
- **rewrite safety setpoints** — turning the device's *own* protections into a weapon,
  or disabling them entirely. On the heat pump that is not just lost generation: forcing
  the heating off in winter risks frozen pipes, driving the hot-water setpoint up scalds
  at the tap, and dropping it (or disabling the Legionella cycle) leaves the tank in the
  bacterial growth range — safety-of-life consequences, over the same unauthenticated wire.

### What actually protects you

- **Never expose Modbus to the internet.** Not behind a port-forward, not "just for
  monitoring." Check your perimeter; search engines like Shodan already index exposed
  `502`.
- **Segment the network.** Field devices belong on an isolated network reachable only
  by their gateway — exactly the `field_net` in the secure compose file.
- **Put access behind a VPN / jump host** with real authentication.
- **Make the gateway read-only** where you only need monitoring; terminate control at a
  component that *does* authenticate.
- **Use authenticated transports** where available (e.g. Modbus/TCP Security — TLS with
  client certs, per IEC/the Modbus Organization), or tunnel over mTLS.
- **Defense in depth on the device:** both PLCs here have a `SAFETY_CLAMP` flag
  (`SAFETY_CLAMP=1`) that makes them reject out-of-range setpoints — the heat pump, for
  instance, clamps the hot-water setpoint back to a safe band and restores the compressor
  dwell and protections. It helps — but notice
  it does nothing for confidentiality or the kill-switch, because the protocol itself is
  still unauthenticated. There is no substitute for keeping the port off hostile
  networks.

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
  modbus_server.py # shared Modbus datastore block + async server used by both PLCs
  plc/            # solar-inverter server, solar-day simulation, control/safety policy
  heatpump/       # heat-pump server, thermal simulation, SG Ready + protection policy
  gateway/        # Modbus client for both devices + FastAPI REST + the HEMS loop
  hmi/            # FastAPI + WebSocket + Chart.js smart-home dashboard
  attacker/       # recon (pwntools) + solar and heat-pump exploit scenarios (pymodbus)
```

## License

[MIT](LICENSE) — provided for education and authorized security testing only. See the
ethics note at the top.
