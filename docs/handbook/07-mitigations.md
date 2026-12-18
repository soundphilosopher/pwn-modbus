# 07 · Mitigations

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: what actually reduces the risk, ordered from "the one that
matters most" down, and what each does *not* fix.

## Keep Modbus off hostile networks (the one that matters)

- No internet exposure, not even "just for monitoring"; no naive port-forward.
- Check your own perimeter (Shodan/Censys) → [[links]].

## Segment the network (zones & conduits)

- Field devices reachable only by their gateway — the lab's `field_net`.
- VLANs / firewalls / an isolated OT segment; VPN or jump host for remote access.
- Map to IEC 62443 conduits → [01 · Primer](01-ot-ics-primer.md).

## Broker and constrain control

- Make the gateway **read-only** where only monitoring is needed.
- Terminate control at a component that authenticates; validate ranges there.

## Authenticated transport where it exists

- Modbus/TCP Security (TLS + client certs), or tunnel over mTLS.
- Why most field gear still can't do this → defense in depth below.

## Defense in depth on the device

- The lab's `SAFETY_CLAMP` flag: reject out-of-range setpoints, restore protections/dwell.
- **What it does *not* fix**: confidentiality, the kill-switch, the output relay — because
  the protocol is still unauthenticated. Detection ≠ mitigation.

## Detect & respond

- The gateway's meter-vs-inverter cross-check and the HMI tamper warning.
- Logging/alerting, anomaly detection, and *wiring something to act on it*.
- Monitoring of the control-plane, not just the process.

## A practical checklist for homes & small vendors

- Concrete, do-this-today list for installers and prosumers → ties to
  [02 · Private sector](02-private-sector.md).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
