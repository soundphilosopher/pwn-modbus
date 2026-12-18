# 05 · Threat model

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: a structured threat model of the lab using recognized
frameworks, so the attacks in [06](06-attacks.md) are consequences of the model rather
than a list of tricks.

## Assumptions & scope

- What is trusted (the physics, the gateway code) and what is not (anything on the wire).
- Attacker positions: on `exposed_net`, on the LAN, a malicious installer, a compromised
  cloud bridge.
- The central assumption the lab breaks: **network location = authorization**.

## STRIDE over the system

- **Spoofing** — no identity on Modbus; HMI vs attacker indistinguishable.
- **Tampering** — write any setpoint; corrupt meter calibration.
- **Repudiation** — no logging/attribution on the wire.
- **Information disclosure** — full register read, serials, config.
- **Denial of service** — kill-switch, output relay, stop commands.
- **Elevation of privilege** — N/A in protocol terms *because there are no privileges at all*.

## MITRE ATT&CK for ICS mapping

- Map each lab action to technique IDs (e.g. *Unauthorized Command Message*, *Modify
  Parameter*, *Manipulation of Control*, *Spoof Reporting Message*, *Denial of Service*).
- A table: attack → tactic → technique ID → device. Cross-referenced in
  [06 · Attacks](06-attacks.md). → [[links]]

## Attack trees

- Root goals: "cut comfort", "endanger safety", "commit metering fraud", "hide the attack".
- Branches down to the specific unauthenticated writes.

## Consequence / risk rating

- Likelihood × impact per scenario; safety-of-life calls (scald, Legionella, frost,
  overpressure, loss of backup power).
- Why detection ≠ mitigation (the meter cross-check that the HEMS ignores).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
