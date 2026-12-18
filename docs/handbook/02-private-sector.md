# 02 · OT/ICS in the private & small-vendor sector

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: the underserved angle this project is really about — OT is no
longer only refineries and water plants. Homes, prosumers and one- or two-person
installers now run real industrial protocols, usually with none of the segmentation a
plant has.

## "Shadow OT" at home

- The modern home has field devices: PV inverters, battery storage, heat pumps, EV
  chargers, energy meters, ventilation, pumps, UPS — the exact set this lab simulates.
- Most speak **Modbus/TCP, BACnet, or a vendor cloud**; many expose Modbus on the LAN for
  a local home-energy manager.
- Why it ends up exposed: port-forwards "for monitoring", cloud-bridge boxes, installer
  remote-access, flat Wi-Fi, no VLANs.

## The small-vendor / installer reality

- Small integrators commission PV + heat-pump + HEMS systems with default settings and
  remote access for support.
- Fleet risk: one installer's remote-maintenance credential or exposed gateway = many
  homes.
- Supply-chain-of-trust at micro scale.

## Why the Purdue model mostly doesn't apply

- Flat networks, cloud-first data flows, no DMZ, no OT staff — contrast with
  [01 · Primer](01-ot-ics-primer.md).
- Where it *does* appear: larger smart buildings / BAS (BACnet, KNX), commercial PV.
- 62443 zones & conduits as the realistic target even for a house.

## What's actually at stake

- Comfort and bills (heating off, metering fraud).
- **Safety**: scald/Legionella (hot water), frost damage (pipes, MVHR core), overpressure
  (plumbing), loss of backup power (UPS) → detailed in [06 · Attacks](06-attacks.md).
- Aggregated grid effects: SG Ready / curtailment hijacked at fleet scale.

## Real-world exposure

- Shodan/Censys already index exposed `502`; reference figures and sources → [[links]].
- Notable incidents and what they teach (Oldsmar, fleet inverter curtailment concerns).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
