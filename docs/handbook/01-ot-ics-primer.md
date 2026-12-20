# 01 · OT/ICS primer

This chapter gives you the vocabulary and the two mental models the rest of the handbook
leans on: what **Operational Technology** is, why it behaves nothing like the IT you may
already know, what an **Industrial Control System** is actually made of, and how these
networks are *supposed* to be segmented. If the acronyms here are unfamiliar, keep the
[glossary](glossary.md) open in another tab — every bold term is defined there.

The through-line: OT security is strange not because the attacks are clever, but because
the systems were built on an assumption that quietly stopped being true — that the network
was physically isolated, so the equipment on it never needed to defend itself. This lab is
a small, safe demonstration of what happens when that assumption breaks.

## Operational Technology, and why it isn't IT

**Operational Technology** is the hardware and software that runs a *physical* process —
it moves water, spins a motor, heats a tank, opens a valve, pushes power onto a grid.
**Information Technology** moves *data*. That one difference cascades into almost every
security decision, because the two worlds optimize for opposite things.

IT security is usually taught as the **CIA triad** — **C**onfidentiality, then
**I**ntegrity, then **A**vailability. Keep secrets secret first; keep data correct; keep
the service up. OT inverts it into what practitioners call the **AIC triad**:

| Priority | IT (CIA) | OT (AIC) |
| --- | --- | --- |
| 1st | Confidentiality | **Availability & safety** |
| 2nd | Integrity | Integrity |
| 3rd | Availability | Confidentiality |

A leaked spreadsheet is an IT disaster; for a heat pump nobody cares who reads the flow
temperature. But a control loop that *stops responding*, or a safety setpoint that is
silently *wrong*, can freeze pipes, scald a tap, or drop the power to a server room. In OT,
**availability and safety come first**, and that priority order shapes everything else.

Two more properties make OT genuinely different to defend:

- **Lifecycles are measured in decades.** A PLC or an inverter can run 15–25 years. It is
  not rebooted on a whim, rarely patched, and often can't be — the vendor may be gone, the
  firmware unsigned, the maintenance window nonexistent because the process must keep
  running. "If it works, don't touch it" is a safety instinct, not laziness.
- **The protocols predate the threat.** **Modbus** (the focus of this lab) dates to 1979.
  It has **no authentication, no authorization, and no encryption** — not because its
  designers were careless, but because it was meant to run over a short serial cable inside
  one cabinet. The security model *was* the wiring.

Put those together and you get the core fragility: **legacy, unauthenticated protocols
survived into the networked era because everyone assumed the network was isolated.** The
moment a control network touches anything untrusted — a corporate LAN, a cloud bridge, a
home Wi-Fi, a port-forward "just for monitoring" — the wiring is no longer the security
model, and there is nothing underneath it. That is the entire plot of this lab; see
[04 · Attack surface](04-attack-surface.md) and [05 · Threat model](05-threat-model.md)
for what falls out of it.

## What an ICS is actually made of

An **Industrial Control System** is the whole stack that turns a human intention ("keep
the tank at 55 °C") into physical action and back into a reading on a screen. It is easiest
to understand as layers, from the metal upward.

- **The process and its I/O (the field).** At the bottom are **sensors** (a temperature
  probe, a CO₂ sensor, a current transformer) and **actuators** (a relay, a motor, a
  valve). They have no intelligence; they just measure and move.
- **Controllers.** A **PLC (Programmable Logic Controller)** reads the sensors, runs the
  control logic, and drives the actuators. Close cousins are the **RTU (Remote Terminal
  Unit)**, used at remote/telemetry sites, and the **IED (Intelligent Electronic Device)**,
  a smart field device common in power systems. In this lab, *each simulated device is a
  PLC* — the inverter, heat pump, meter, ventilation (MVHR), water pump (VFD), backup
  power (UPS) and EV charger are all PLCs exposing a Modbus register map.
- **Supervision.** Above the controllers sits the **HMI (Human-Machine Interface)** — the
  operator's screen — and, across many controllers, **SCADA** (Supervisory Control and Data
  Acquisition) or a **DCS** (Distributed Control System). This is where a human is
  *supposed* to change a setpoint. The lab's web dashboard is the HMI.
- **Operations.** Higher still are **historians** (time-series databases of everything the
  process did), engineering workstations, and production-management systems.
- **The bridge.** Something has to translate the field's industrial protocols into
  something the upper layers and IT can consume. That **gateway / protocol converter** is
  often the single most security-relevant box in the system, because it is the one thing
  that talks to both sides. The lab's **ICS gateway** plays exactly this role: it speaks
  Modbus southbound to the PLCs and REST/JSON northbound to the HMI, and it runs the
  home-energy manager (HEMS) on top.

Mapping the lab onto those layers:

| ICS layer | In this lab |
| --- | --- |
| Field I/O + control | the seven PLCs (inverter, heat pump, meter, ventilation (MVHR), water pump (VFD), backup power (UPS), EV charger) |
| Supervision (HMI) | the web dashboard |
| Bridge (gateway) | the ICS gateway + HEMS |
| "Enterprise" | your browser (and, in a real home, the vendor cloud) |

[03 · Architecture](03-architecture.md) walks the lab's actual wiring and network
segments; this chapter is about the general shape.

## The Purdue model

The canonical way to draw those layers is the **Purdue model** — more formally the Purdue
Enterprise Reference Architecture (PERA), echoed in the **ISA-95** standard. It assigns
every asset to a numbered **level** and draws a strict hierarchy, where each level is
supposed to talk only to its immediate neighbours.

| Level | Name | Examples |
| --- | --- | --- |
| **0** | Physical process | sensors, actuators, motors, valves |
| **1** | Basic control | PLCs, RTUs, IEDs |
| **2** | Area supervisory control | HMIs, local SCADA, local historians |
| **3** | Site operations | central historian, MES, engineering workstations |
| **3.5** | **Industrial DMZ** | the brokered buffer between OT and IT |
| **4** | Site business / logistics | ERP, scheduling, email |
| **5** | Enterprise | corporate IT, internet |

Levels 0–3 are **OT**; levels 4–5 are **IT**; and the star of the show is **Level 3.5, the
industrial DMZ** — a demilitarized zone that brokers *every* crossing between the two
worlds so that nothing on the enterprise side ever talks straight to a PLC. The model's one
big rule is **adjacency**: traffic flows between neighbouring levels through controlled
interfaces, never leapfrogging from Level 5 down to Level 1.

**What the model buys you** is a clean answer to "who is allowed to talk to the controller?"
— only Level 2, through defined paths, with the DMZ as the checkpoint between OT and IT. It
makes segmentation a design principle instead of an afterthought, and it gives everyone a
shared map to argue over.

**What it quietly assumes** is a large, hierarchical plant with dedicated OT staff, a real
DMZ, and devices that *don't* reach out on their own. Those assumptions hold in a refinery.
They fall apart the moment a device phones home to a vendor cloud, or the network is flat,
or there is no "operations layer" at all — which is exactly the situation in a house or a
small installer's deployment. That mismatch is the subject of
[02 · The private & small-vendor sector](02-private-sector.md), and it is why the Purdue
model, while still the best shared vocabulary, is increasingly seen as *dated*: cloud,
Industrial IoT and zero-trust have flattened the neat hierarchy it was built around.

## IEC 62443: zones & conduits

The modern successor framing comes from **IEC 62443**, the leading series of industrial
cybersecurity standards. Instead of a fixed ladder of levels, it asks you to group assets
into **zones** by *risk* and to treat every connection between zones as a **conduit** that
must be explicitly defined and defended. Same instinct as Purdue — isolate and broker — but
expressed as "segment by risk and control every crossing" rather than "obey the level
numbers."

A few terms you'll meet:

- **Zone** — a group of assets with a shared security need (e.g. "the field devices").
- **Conduit** — a controlled communication path between zones (e.g. "PLCs talk to the
  gateway, and *only* the gateway"). Everything else is denied.
- **Security Levels (SL 1–4)** — a graded target for how strong a zone/conduit's protection
  must be, from SL 1 (casual/accidental misuse) up to SL 4 (a well-resourced, determined
  attacker). You set a *target* SL per zone and design to meet it.
- **Roles** — the standard explicitly splits responsibility between the **asset owner**,
  the **product supplier**, and the **integration/maintenance provider** — which maps neatly
  onto a homeowner, a device vendor, and a small installer.

This lens fits a home far better than strict Purdue, because a house has no Level 3
operations tier to speak of — but it *does* have assets of very different risk (a PV
inverter vs. the home network) that should sit in different zones, with the one gateway as
the single brokered conduit between them. That is precisely how the lab is segmented, and
[03 · Architecture](03-architecture.md) maps each `*_net` in the compose files onto a 62443
zone. When [07 · Mitigations](07-mitigations.md) says "segment the network," this is the
model it means.

## The protocols you'll meet

Control systems are a zoo of protocols; you only need to recognize a handful.

- **Modbus / Modbus/TCP** — this lab's focus. A dead-simple request/response protocol: a
  client reads and writes 16-bit **registers** (and single-bit **coils**) on a server over
  **TCP port 502**, selecting the operation with a **function code**. There is **no
  authentication and no encryption** — anyone who can open the TCP connection can read every
  value and write every setpoint. See the [glossary](glossary.md) for the register/function
  model, and [04 · Attack surface](04-attack-surface.md) for why that matters.

The neighbours, so you can place them when you see them:

| Protocol | Where you'll meet it | Security note |
| --- | --- | --- |
| **DNP3** | power & water utilities | has an authenticated *Secure* variant |
| **OPC UA** | modern plant interoperability | authenticated **and** encrypted — the direction OT *should* move |
| **BACnet / KNX** | building HVAC, lighting | common in commercial and some smart-home installs |
| **M-Bus** | utility metering | European metering standard |
| **Profibus / Profinet** | Siemens-ecosystem automation | fieldbus / industrial Ethernet |
| **Matter / Zigbee / Z-Wave** | consumer smart home | app/cloud-centric, *not* field buses |

The takeaway is simple: the authenticated, encrypted options exist (OPC UA, Modbus/TCP
Security, DNP3 Secure), but the overwhelming installed base — especially in homes and small
deployments — still speaks the plain, trusting, legacy versions. Which is why the only
reliable control, the one [07 · Mitigations](07-mitigations.md) returns to again and again,
is to keep those protocols off any network an attacker can reach.

## Takeaways

- OT puts **availability and safety first**; defenses that help IT (reboots, patches,
  "fail closed") can be the wrong move on a process that must keep running.
- The classic ICS stack is **field I/O → controllers (PLC/RTU/IED) → supervision
  (HMI/SCADA) → operations**, bridged to IT by a **gateway** — and the gateway is the
  box that matters most.
- The **Purdue model** gives everyone a shared map and a rule (segment by level, broker the
  OT/IT crossing at the DMZ), but it assumes a plant, not a house.
- **IEC 62443 zones & conduits** — segment by risk, control every crossing — is the better
  fit for the private/small-vendor world, and the model this lab is built on.
- **Modbus has no security of its own.** That is not a bug to patch; it is a property to
  design around by controlling who can reach the wire.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
