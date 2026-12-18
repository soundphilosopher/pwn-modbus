# 01 · OT/ICS primer

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: the vocabulary and the two reference models you need before the
rest of the handbook — what Operational Technology is, how it differs from IT, and how ICS
networks are *supposed* to be segmented.

## OT vs IT

- Different priorities: IT optimizes **confidentiality → integrity → availability**; OT
  inverts it to **availability/safety first** (the "AIC" vs "CIA" triad). → [[glossary]]
- Different lifecycles: 15–25-year equipment, no reboots, no patch windows, "if it works
  don't touch it."
- Why that makes OT fragile: unauthenticated legacy protocols survive because the network
  was assumed to be physically isolated.

## What an ICS is made of

- Field layer: sensors, actuators, **PLC / RTU / IED**.
- Supervisory layer: **HMI / SCADA / DCS**.
- The **gateway / protocol converter** that bridges field buses to IT/REST.
- Historians, engineering workstations.
- Map each to the devices in this lab → [03 · Architecture](03-architecture.md).

## The Purdue model (PERA / ISA-95)

- Levels 0–5 and the **L3.5 OT/IT DMZ**; the "each level talks only to its neighbours" rule.
- What it buys you and what it assumes.
- Why it is considered dated (cloud, IIoT, zero-trust) — see the discussion in
  [02 · Private sector](02-private-sector.md).

## IEC 62443 zones & conduits

- Segment by **risk**, broker **every** crossing — the modern successor framing.
- Zones, conduits, security levels (SL 1–4).
- Why this lens fits a home better than strict Purdue.

## Key protocols at a glance

- **Modbus/TCP** (this lab's focus): no auth, no encryption, function codes, register
  model → [[glossary]].
- Neighbours: DNP3, OPC UA, BACnet, KNX, M-Bus, Profinet; consumer IoT (Matter, Zigbee).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
