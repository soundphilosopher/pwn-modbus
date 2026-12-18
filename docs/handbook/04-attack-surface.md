# 04 · Attack surface

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: an enumeration of everything reachable on the wire — per
interface and per device — independent of any specific exploit. (The exploits themselves
are in [06 · Attacks](06-attacks.md).)

## By interface

- **Modbus/TCP :502** — no auth, no authz, no encryption. Read any register, write any
  holding register. Function codes in scope.
- **Gateway REST / WebSocket** — the `/config` write path and `/telemetry` read path.
- **HMI** — serves the static app; relays config.
- **Trust relationships** — HEMS trusting the meter; gateway cross-checks.

## By device

A table, per device: exposed registers (read vs read/write), the safety-relevant
setpoints, and the worst-case effect of a malicious write.

- **Solar inverter** — connect/disconnect, power-limit, trip setpoints.
- **Heat pump** — on/off, mode, room/flow/DHW setpoints, SG Ready, frost & Legionella.
- **Grid meter** — CT ratio / offset calibration (sensor the HEMS trusts).
- **MVHR** — fan level, mode, CO₂ target, exchanger frost protection.
- **VFD** — run/stop, frequency ceiling, pressure setpoint, min-run (anti-short-cycle).
- **UPS** — output relay, charger, alarm, self-test, low-battery threshold.

## What makes a register dangerous

- Actuator vs **sensor** (a lie to the meter moves the heat pump).
- Protection setpoints as weapons (disable vs invert).
- Clamp-able vs not (`SAFETY_CLAMP`) → [07 · Mitigations](07-mitigations.md).

## Reconnaissance

- How a SunSpec/Modbus scan fingerprints each device (what `recon` does).
- Shodan/Censys as the internet-scale version → [[links]].

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
