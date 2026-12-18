# 06 · The attacks

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: a deep dive on every attack the lab ships — mechanism, the
registers it writes, what you see on the HMI, the real-world consequence, the MITRE ATT&CK
for ICS technique it maps to, and how to defend it.

Each entry follows the same template:

> **Mechanism** · **Registers written** · **Observable effect (HMI + flags)** ·
> **Real-world consequence** · **ATT&CK technique** · **Defense** → [07](07-mitigations.md)

## Solar inverter

- `recon` — unauthenticated fingerprint/read.
- `killswitch` / `cap` — disconnect / throttle generation.
- `overvolt` — move the over-voltage trip setpoint.
- `restore`.

## Heat pump

- `freeze` — force off / SG blocked in winter (frost risk).
- `scald` / `legionella` — drive the DHW setpoint dangerously high / low.
- `disable-protection` — switch off frost + Legionella cycles silently.
- `compressor-abuse` — zero the dwell / force SG ordered.
- `hp-restore`.

## Grid meter (attacking the automation)

- `meter-spoof` — fake export to hijack the HEMS.
- `meter-overbill` / `meter-blackout` — corrupt the CT ratio.
- `meter-restore`.
- The lesson: a lie to a **sensor** moves a different device.

## Ventilation (MVHR)

- `mvhr-stop` — CO₂ climbs.
- `mvhr-overspeed` — fans past rating.
- `mvhr-frost-off` — ice the exchanger.
- `mvhr-restore`.

## Water pump (VFD)

- `vfd-overpressure` — dead-head the pump.
- `vfd-shortcycle` — zero the min-run time.
- `vfd-stop`.
- `vfd-restore`.

## UPS

- `ups-kill` — open the output relay.
- `ups-drain` — charger off + held self-test.
- `ups-silence` — mute the alarm.
- `ups-restore`.

## The common thread

- Every one is an unauthenticated read or write. No exploit, no credential — just TCP.
- Tie back to [05 · Threat model](05-threat-model.md).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
