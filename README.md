# pwn-modbus

**A hands-on lab that shows why you must never expose Modbus to the internet.**

Modbus/TCP — the protocol that still runs much of the world's industrial equipment,
including solar inverters — has **no authentication, no authorization, and no
encryption**. Anyone who can open a TCP connection to port `502` can read every sensor
and *write every setpoint*. This project makes that real: a simulated solar-inverter
PLC, a proper control dashboard (HMI), an ICS gateway between them, and an attacker
that turns the inverter off and corrupts its safety settings **while you watch the HMI
react in real time**.

> ⚠️ **Scope & ethics.** Everything here is *simulated* and runs on your own machine /
> a local Docker network. The included attacker tools exist to demonstrate the risk
> against **this lab's own PLC**. Pointing them at any device you do not own and have
> explicit permission to test is illegal. Don't.

![The pwn-modbus HMI: live power-flow graphs for incoming PV, power used and power saved, alongside the inverter control panel](docs/hmi.png)

*The operator HMI — live generation, load and export, with controls that write
straight through to the PLC over Modbus.*

---

## What's inside

| Component | What it is | Tech |
| --- | --- | --- |
| **PLC** | A fake solar inverter: a Modbus/TCP server exposing a realistic **SunSpec** register map, driven by a solar-day physics simulation. No auth, by design. | `pymodbus` |
| **Gateway (ICS)** | Polls the PLC over Modbus, decodes SunSpec into clean JSON, and translates config changes back into Modbus writes. The only thing the HMI talks to. | `FastAPI` |
| **HMI** | A dark SCADA-style web dashboard: live power-flow graphs + an inverter control panel. | `FastAPI` + WebSocket + `Chart.js` |
| **Attacker** | A CLI of unauthenticated Modbus attacks: recon, full read, kill-switch, throttle, and safety-setpoint corruption. | `pwntools` + `pymodbus` |

### Architecture

![Architecture: the PLC sits on an isolated field_net reachable only through the gateway; the attacker on exposed_net can reach the PLC's Modbus port only when the exposed overlay publishes it, shown as the red dashed path](docs/architecture.svg)

<details>
<summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
    Browser(["Your browser"])

    subgraph field [field_net - internal and isolated]
        PLC["PLC<br/>SunSpec solar inverter<br/>Modbus/TCP :502"]
    end

    GW["Gateway / ICS<br/>:8001"]

    subgraph control [control_net]
        HMI["HMI dashboard<br/>:8000"]
    end

    subgraph exposed [exposed_net]
        ATT[Attacker]
    end

    PLC <-->|Modbus/TCP| GW
    GW <-->|REST / WebSocket| HMI
    Browser --> HMI
    ATT -. "Modbus/TCP, no auth (exposed overlay only)" .-> PLC

    linkStyle 3 stroke:#dc3c3d,stroke-width:2px
```

</details>

The gateway is the only component on both `field_net` and `control_net`, so in the
secure topology it is the sole path to the PLC. The red dashed arrow is the dangerous
shortcut the `docker-compose.exposed.yml` overlay opens up — putting the PLC's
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
C="docker compose -f docker-compose.yml -f docker-compose.exposed.yml run --rm attacker pwn-attacker --host plc --port 502"

$C recon            # fingerprints the inverter — make, model, serial, firmware
$C dump             # reads ALL telemetry and setpoints, unauthenticated
$C killswitch       # Conn=0 → the generation graph drops to zero
$C cap --pct 10     # throttles output to 10% → graph flat-lines at the ceiling
$C overvolt         # corrupts the over-voltage trip → inverter FAULTs and stops
$C restore          # put everything back to safe defaults
```

Every one of those took no password, no key, no exploit — just a TCP connection.

---

## Quickstart (local, no Docker)

You need [uv](https://docs.astral.sh/uv/). Run each component in its own terminal:

```bash
uv sync
uv run pwn-plc        # inverter on 127.0.0.1:5020
uv run pwn-gateway    # ICS gateway on :8001
uv run pwn-hmi        # dashboard on http://localhost:8000
```

Then attack the (locally exposed) PLC:

```bash
uv run pwn-attacker --port 5020 recon
uv run pwn-attacker --port 5020 killswitch
uv run pwn-attacker --port 5020 restore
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
  or disabling them entirely.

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
- **Defense in depth on the device:** the PLC here has a `SAFETY_CLAMP` flag
  (`SAFETY_CLAMP=1`) that makes it reject out-of-range setpoints. It helps — but notice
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
  sunspec/   # register map + value codec + in-memory store (the realism core)
  plc/       # the Modbus server, physics simulation, and control/safety policy
  gateway/   # Modbus client + FastAPI REST translation
  hmi/       # FastAPI + WebSocket + Chart.js dashboard
  attacker/  # recon (pwntools) + exploit scenarios (pymodbus)
```

## License

[MIT](LICENSE) — provided for education and authorized security testing only. See the
ethics note at the top.
