# Glossary

Categorized terms used across the lab and the handbook. Definitions are deliberately short
and oriented to *this project*; the [link gallery](links.md) has authoritative sources.

## Protocols, buses & data models

- **Modbus** — a 1979 industrial protocol: a simple request/response master→slave model.
  Still ubiquitous. Has **no authentication, authorization or encryption**.
- **Modbus/TCP** — Modbus framed over TCP, normally on **port 502**. The lab's focus.
- **Modbus/RTU** — the serial (RS-485) variant of Modbus.
- **Function code** — the operation in a Modbus request (e.g. `0x03` read holding
  registers, `0x06` write single register, `0x10` write multiple registers).
- **Coil / discrete input** — single-bit Modbus data (read/write vs read-only).
- **Holding register / input register** — 16-bit Modbus data; holding registers are
  read/write, input registers read-only. Setpoints live in holding registers.
- **Unit ID / slave ID** — addresses a device behind a gateway on one Modbus connection.
- **Scale factor (SF)** — a register whose value is the power-of-ten exponent applied to
  another register, so 16-bit integers can carry decimals (e.g. `234` + SF `-1` = 23.4).
- **SunSpec** — an open, standardized Modbus register model for PV inverters and other DER
  (the `"SunS"` marker, Common/Inverter/Controls models). The solar PLC uses it.
- **SG Ready (Smart Grid Ready)** — a standard for heat pumps: two binary inputs encode
  four states — `10` blocked, `00` normal, `01` encouraged, `11` ordered.
- **DNP3** — a utility/SCADA protocol common in power and water (has a secure variant).
- **OPC UA** — a modern, authenticated, encrypted industrial interoperability protocol;
  the direction OT *should* move.
- **BACnet / KNX** — building-automation protocols (HVAC, lighting) in commercial and some
  residential installs.
- **M-Bus / Meter-Bus** — a European standard for utility metering.
- **MQTT** — lightweight pub/sub messaging; the usual transport for cloud-tethered IoT.
- **Matter / Zigbee / Z-Wave** — consumer smart-home protocols (not field buses).
- **Profibus / Profinet** — Siemens-ecosystem fieldbus / industrial Ethernet.

## Devices & roles

- **PLC (Programmable Logic Controller)** — the field controller running the process; each
  simulated device here is a PLC.
- **RTU (Remote Terminal Unit)** — a PLC-like device for remote/telemetry sites.
- **IED (Intelligent Electronic Device)** — a smart field device (relays, meters) in power
  systems.
- **HMI (Human-Machine Interface)** — the operator's screen; this lab's web dashboard.
- **SCADA** — Supervisory Control and Data Acquisition: the supervisory layer over many
  PLCs/RTUs.
- **DCS (Distributed Control System)** — a plant-wide control system; SCADA's close cousin.
- **Gateway / protocol converter** — bridges a field bus (Modbus) to IT (REST/JSON); the
  lab's ICS gateway.
- **Historian** — a time-series database of process data.
- **HEMS (Home Energy Management System)** — automation that balances generation, storage
  and loads; here it drives SG Ready from PV surplus.
- **BMS / BAS (Building Management / Automation System)** — building-wide HVAC/energy
  control.
- **VFD (Variable-Frequency Drive)** — a motor drive that varies frequency to control pump
  or fan speed. The water-pump PLC.
- **UPS (Uninterruptible Power Supply)** — battery backup for critical loads.
- **MVHR (Mechanical Ventilation with Heat Recovery)** — balanced ventilation that recovers
  heat from exhaust air.
- **CT (Current Transformer) / CT ratio** — the sensor and scaling an energy meter uses;
  corrupting the ratio falsifies every reading.
- **Inverter / DER** — PV inverter; "Distributed Energy Resource" more broadly.

## Architecture & network

- **OT (Operational Technology)** — hardware/software that runs physical processes.
- **IT (Information Technology)** — business computing; different priorities to OT.
- **IIoT (Industrial IoT)** — networked, often cloud-connected industrial devices.
- **Purdue model (PERA) / ISA-95** — the layered reference architecture (Levels 0–5) for
  ICS, with an **L3.5 OT/IT DMZ**. See [01 · Primer](01-ot-ics-primer.md).
- **Zones & conduits** — the IEC 62443 segmentation model: group assets into zones, broker
  every crossing (conduit).
- **DMZ (Demilitarized Zone)** — a brokered buffer network between OT and IT.
- **Field network** — the isolated segment the PLCs live on (`field_net` here).
- **Air gap** — physical network isolation; often assumed, rarely real.
- **Jump host / bastion** — a hardened, authenticated hop for remote access.
- **Segmentation** — dividing a network to limit reach; the lab's core defense.
- **North-/southbound** — toward IT/cloud (north) vs toward field devices (south).

## Security & threat modeling

- **CIA / AIC triad** — Confidentiality, Integrity, Availability. OT inverts the order to
  **Availability (and safety) first**.
- **Attack surface** — everything reachable/exploitable; see [04](04-attack-surface.md).
- **Threat model** — a structured account of who attacks what, how; see [05](05-threat-model.md).
- **STRIDE** — a threat taxonomy: Spoofing, Tampering, Repudiation, Information disclosure,
  Denial of service, Elevation of privilege.
- **Attack tree** — a goal broken into branches of sub-steps/exploits.
- **MITRE ATT&CK for ICS** — a knowledge base of adversary tactics/techniques specific to
  control systems; the lab's attacks map to its technique IDs.
- **Kill chain** — the staged model of an intrusion (recon → … → impact).
- **CVE / CVSS** — a catalogued vulnerability / its severity score.
- **Defense in depth** — layered controls so one failure isn't total.
- **Fail-safe / fail-secure** — the safe state a device falls to on fault.
- **SIS (Safety Instrumented System)** — the independent safety layer in a plant (what the
  lab's `SAFETY_CLAMP` gestures at).
- **Zero trust** — "never trust, always verify"; the antidote to "network location =
  authorization."

## Standards & bodies

- **IEC 62443** — the leading series of standards for industrial cybersecurity (zones &
  conduits, security levels SL 1–4).
- **NIST SP 800-82** — NIST's *Guide to Operational Technology Security*.
- **ISA** — the International Society of Automation (co-develops IEC 62443, ISA-95).
- **NERC CIP** — mandatory cybersecurity standards for the North American bulk power system.
- **CISA** — US Cybersecurity and Infrastructure Security Agency; publishes ICS advisories.
- **ENISA / NCSC** — EU and UK cybersecurity agencies.

## Commissioning & lifecycle

- **FAT (Factory Acceptance Test)** — verify the build against spec before deployment.
- **SIT (System Integration Test)** — verify components work together.
- **SAT (Site Acceptance Test)** — verify in the real target environment.
- **Commissioning** — bringing a system into service and proving it meets requirements.
- **As-built** — documentation of what was actually installed (vs designed).

## Process & safety terms used here

- **Dead-heading** — running a pump against a closed/zero-flow system; pressure spikes
  toward the shut-off head (the `vfd-overpressure` attack).
- **Short-cycling** — rapid on/off of a motor/compressor; accelerated wear. Prevented by a
  minimum-run time (which `vfd-shortcycle` / `compressor-abuse` remove).
- **Legionella cycle** — a periodic hot-water heat to kill *Legionella* bacteria;
  disabling it or lowering the setpoint is a health risk.
- **Scald risk** — a hot-water setpoint driven dangerously high.
- **Frost protection** — keeping water/cores above freezing; disabling it in winter risks
  burst pipes or an iced MVHR exchanger.
- **Affinity laws** — the pump relationships (flow ∝ speed, pressure ∝ speed²) the VFD
  simulation uses.

---
[← Handbook index](../README.md) · [Links](links.md)
