# 03 · Architecture

This chapter walks the lab's actual construction — the components, the three networks, the
data and control paths — and maps all of it onto the two reference models from
[01 · the primer](01-ot-ics-primer.md). If chapters 01 and 02 were the *why*, this is the
*what*: a small but honest control system you can run, break, and reason about.

## The components

The lab is seven field devices behind a gateway, with an operator dashboard on one side and
an attacker on the other:

- **Field devices (PLCs).** Seven Modbus/TCP servers — a **solar inverter**, a **heat pump**,
  a **grid meter**, a **ventilation unit (MVHR)**, a **water pump (VFD)**, a **backup
  power supply (UPS)**, and an **EV charger** (EVSE). Each
  runs a small physics/behaviour simulation and exposes a register map an operator (or an
  attacker) can read and write. No authentication, by design.
- **The ICS gateway.** A FastAPI service that is a **Modbus client** southbound and a
  **REST/WebSocket** server northbound. It polls every PLC, decodes raw registers into clean
  JSON, routes config changes back down as Modbus writes, and runs the **HEMS** (home-energy
  manager) that drives SG Ready from PV surplus. It also cross-checks the meter against the
  inverter to flag tampering.
- **The HMI.** A dark, SCADA-style web dashboard. It never speaks Modbus — only JSON to the
  gateway over REST + a WebSocket.
- **The attacker.** A set of unauthenticated Modbus scenarios (`pwn-attacker`), plus a
  browser **attacker terminal** (`pwn-attacker-web`, served on `:1337`) that wraps them in a
  theatrical hacker console — recon theater, then `run <device> <command>` drives the real
  scenarios so the HMI reacts live. In the secure topology it cannot reach any PLC; the
  exposed overlay is what changes that.

The full component table (with the tech behind each) is in the
[project README](../README.md#whats-inside).

## Diagram

![Lab architecture: seven field-device PLCs on an internal field_net behind the ICS gateway, the HMI and browser on control_net, and the attacker on exposed_net reaching the PLCs only via the exposed overlay](../assets/architecture.png)

The editable Excalidraw source is [`docs/assets/architecture.excalidraw`](../assets/architecture.excalidraw),
rendered to [`architecture.png`](../assets/architecture.png) by
[`tools/diagrams/pngrender.py`](../../tools/diagrams/pngrender.py); see
[the diagram convention](../README.md#diagrams).

## Network topology

Segmentation is the entire lesson, so it is built into the Docker networks in
[`docker-compose.yml`](../../docker-compose.yml):

- **`field_net` (internal).** The seven PLCs and the gateway — and *nothing else*. It is a
  Docker **internal** network with no route to the host or the outside world. This is the
  field zone.
- **`control_net`.** The gateway and the HMI. The HMI publishes port **8000** to your
  browser; that is the only port the secure stack exposes to the host.
- **`exposed_net`.** Where the **attacker** container lives. Crucially, in the secure
  topology the PLCs are **not** on it, so the attacker can open all the TCP connections it
  likes and reach nothing.

The pivotal detail: **the gateway is the only node on two networks** (`field_net` *and*
`control_net`). It is therefore the single path between the field devices and everything
above them — exactly the role a gateway is supposed to play. Inside the containers every PLC
listens on the standard Modbus port **502**; run locally (without Docker) they sit on
**5020–5025**, and the gateway on **8001**, the HMI on **8000**.

### The exposed overlay

[`docker-compose.exposed.yml`](../../docker-compose.exposed.yml) is the deliberate
misconfiguration the lab is about. Layered on top, it does two things: it attaches each PLC
to `exposed_net` (so the attacker container can now reach them) **and** publishes their
Modbus ports to the host (so anything that can reach your machine can too). That is the
digital twin of "we put the field network on the internet" — and it is the moment the
attacks in [06](06-attacks.md) start to land.

## Mapping to the reference models

The lab is small, so the mapping is loose — but it is real.

**Purdue model** ([primer](01-ot-ics-primer.md#the-purdue-model)):

| Purdue level | In the lab |
| --- | --- |
| L0 / L1 — field & control | the seven PLCs |
| L2 — supervision (HMI) | the web dashboard |
| L2/L3 + the L3.5 DMZ | the gateway (the sole OT↔IT bridge) |
| L4 / L5 — enterprise | your browser (and, in a real home, the vendor cloud) |

**IEC 62443 zones & conduits** ([primer](01-ot-ics-primer.md#iec-62443-zones--conduits)):

- Each `*_net` is a **zone**.
- The gateway's two legs are the **conduits** — the brokered crossings between the field
  zone and the control zone.
- The exposed overlay adds a conduit **straight into the field zone**, bypassing the
  gateway. That is the anti-pattern the whole standard exists to prevent, expressed in one
  compose file.

## Data & control flow

Two directions move through the gateway, and the asymmetry between them is the point.

**Telemetry (up).** The gateway's poll loop reads each PLC's holding registers over Modbus,
**decodes** them (applying scale factors, naming fields, resolving enums and flags) into a
flat JSON object per device, adds a combined `home` energy summary, and caches it. The HMI
subscribes over a WebSocket and renders it. The HMI never parses a register itself — the
gateway is the translation layer.

**Control (down).** A setpoint change — from the HMI's config form, from the **HEMS**
automation, or from an **attacker** on the wire — arrives at the gateway (or, for the
attacker, straight at the PLC) and becomes a Modbus **write** to a holding register.

Here is the crux of the entire lab, stated plainly:

> **The PLC cannot tell these writers apart.** A Modbus write from the HMI, from the HEMS,
> and from the attacker are byte-for-byte the same request. There is no identity on the
> wire to check — so network *reachability* is the only thing standing between an attacker
> and operator-level control.

That single fact is what [05 · Threat model](05-threat-model.md) formalizes and what every
attack in [06](06-attacks.md) exploits. The gateway's meter-vs-inverter cross-check is a
small nod at *detecting* a lie, but it cannot *prevent* one — see
[07 · Mitigations](07-mitigations.md) on why detection is not mitigation.

## The register model

Underneath the JSON, every device is just a block of 16-bit **holding registers** (the
read/write Modbus data type; see the [glossary](glossary.md)).

- **SunSpec for the inverter.** The solar PLC follows the open **SunSpec** information
  model — the `"SunS"` identity marker at register `40001`, a Common block (manufacturer /
  model / serial), an Inverter model (AC power, voltage, frequency, energy), and an
  immediate-controls model (connect/disconnect, power-limit %). A real SunSpec scanner would
  fingerprint it exactly the way the lab's `recon` does.
- **Vendor-style maps for the rest.** The heat pump, meter, ventilation (MVHR), water pump
  (VFD), backup power (UPS) and EV charger each use a plausible, documented holding-register
  layout — there is no cross-vendor standard for
  these, but the shapes are realistic (temperatures and setpoints as scaled integers, an
  operating mode, status/fault bitfields, writable controls).

A few conventions worth knowing when you read the code:

- **`BASE_REGISTER = 40001`.** A point's human register number is `40001 + offset`; offset
  `0` is register `40001`. (The protocol itself is zero-based on the wire, which is why the
  store's data block adjusts by one — a classic Modbus off-by-one.)
- **Scale factors.** 16-bit integers can't hold decimals, so a value register is paired with
  a **scale factor** register — the power-of-ten exponent to apply (e.g. `234` with SF `-1`
  reads as 23.4). The shared `RegisterStore` encodes/decodes these so the rest of the code
  works in engineering units.
- **One shared store + server.** All seven devices reuse the same `RegisterStore(register_map)`
  plus a common async Modbus server, so each new device is really just a register map, a
  simulation, and a control/safety policy.

With the shape of the system in hand, [04 · Attack surface](04-attack-surface.md) enumerates
exactly what is reachable on it.

## Takeaways

- The lab is **seven PLCs behind one gateway**, with the HMI and attacker on separate
  networks; the gateway is the only dual-homed node and thus the single conduit.
- **Segmentation is encoded in the compose files**: `field_net` is internal, and the
  `exposed.yml` overlay is the deliberate "put it on the internet" anti-pattern.
- It maps cleanly onto **Purdue** (PLCs=L0/L1, HMI=L2, gateway=the DMZ) and **62443**
  (nets=zones, gateway legs=conduits).
- Telemetry and control both flow through the gateway, but **the PLC can't authenticate the
  writer** — reachability is the only gate.
- Every device is a block of **holding registers** (SunSpec for the inverter, vendor-style
  for the rest) behind one shared store and server.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
