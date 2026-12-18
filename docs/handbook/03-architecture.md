# 03 · Architecture

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: how the lab is built and how it maps onto the Purdue model and
IEC 62443 zones & conduits.

## The components

- Field devices (Modbus/TCP servers): solar inverter, heat pump, grid meter, MVHR, VFD,
  UPS.
- The **ICS gateway** (Modbus client → REST/WebSocket) and the **HEMS** energy manager.
- The **HMI** (web dashboard).
- The **attacker**.
- Full component table is in the [project README](../README.md#whats-inside).

## Diagram

<!-- Replace with the dark/light Excalidraw pair once rendered (see docs/README.md#diagrams):
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/architecture.dark.svg">
  <img alt="Lab architecture: field devices behind a gateway, HMI on a separate net, attacker reaching in only via the exposed overlay" src="../assets/architecture.light.svg">
</picture>
-->

![Lab architecture](../assets/architecture.svg)

## Network topology

- `field_net` (internal): PLCs ↔ gateway only.
- `control_net`: gateway ↔ HMI.
- `exposed_net`: where the attacker lives — and what the `docker-compose.exposed.yml`
  overlay changes.
- The gateway as the single conduit between zones.

## Mapping to the reference models

- Purdue: L0/L1 = PLCs, L2 = HMI, L2/L3 + DMZ = gateway, L4/L5 = browser/cloud.
- 62443: each `*_net` as a zone, the gateway link as the brokered conduit.
- The exposed overlay = a conduit added straight into the field zone (the anti-pattern).

## Data & control flow

- Telemetry: PLC registers → gateway decode → JSON → HMI.
- Control: HMI/HEMS/attacker → gateway → Modbus write → PLC.
- The core point: **the PLC can't tell these writers apart** → [05 · Threat model](05-threat-model.md).

## The register model

- SunSpec for the inverter; vendor-style holding-register maps for the rest.
- `RegisterStore`, scale factors, `BASE_REGISTER` convention → [[glossary]].

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
