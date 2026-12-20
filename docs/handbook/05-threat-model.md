# 05 · Threat model

[04 · Attack surface](04-attack-surface.md) listed *what is reachable*. This chapter asks
the next questions — *who attacks it, from where, to what end, and how bad is it* — using
recognized frameworks so the attacks in [06](06-attacks.md) read as **consequences of a
model** rather than a bag of tricks. We use three lenses: **STRIDE** (categories of threat),
**MITRE ATT&CK for ICS** (named adversary techniques), and **attack trees** (goals broken
into steps), then finish with a consequence rating.

## Assumptions & scope

Every threat model starts by drawing a trust boundary.

- **Trusted:** the physical simulation (the devices behave like the real thing), the
  gateway and HMI *code*, and the person at the keyboard of a legitimate HMI session.
- **Not trusted:** **anything on the Modbus wire.** A request is a request; its source is
  unknown and unknowable.

Attacker positions we consider — all realistic for the private sector
([02](02-private-sector.md)):

- on **`exposed_net`** (the lab's modelled attacker — the device's Modbus port is reachable
  from an untrusted network);
- on the **home LAN** (a phished laptop, a compromised IoT gadget on a flat network);
- a **malicious or careless installer** with standing remote access;
- a **compromised cloud bridge** that already straddles the LAN and the internet.

All of them collapse to the same capability once they can reach port 502. And that is the
one assumption this whole model is built to expose:

> **Network location is treated as authorization.** The system assumes that *being able to
> reach* a device means you are *allowed to command* it. Break that assumption — put the
> port where an attacker can reach it — and there is no second line.

## STRIDE over the system

STRIDE classifies threats into six categories. Applied to the lab, the striking result is
how many land, and how — in protocol terms — the last one can't even be *attempted*, for the
worst possible reason.

| STRIDE category | In this lab |
| --- | --- |
| **Spoofing** | There is no identity on Modbus, so the HMI, the HEMS and the attacker are indistinguishable writers ([03](03-architecture.md)). Nothing to spoof — because nothing authenticates. |
| **Tampering** | Write any holding register: setpoints, modes, and the meter's **calibration** (tampering with a *sensor* others trust). |
| **Repudiation** | No session, no identity, no audit on the wire — actions are inherently unattributable. |
| **Information disclosure** | One connection reads all telemetry, identity strings and setpoints (recon + confidentiality). |
| **Denial of service** | Kill-switch, output relay, stop commands — availability is trivially deniable. |
| **Elevation of privilege** | *Not applicable — because there are no privileges to elevate.* Every reachable client already has full control. The absence of this category is the alarming part. |

## MITRE ATT&CK for ICS mapping

[ATT&CK for ICS](links.md#standards--frameworks) is the standard taxonomy of adversary
behaviour against control systems. Mapping the lab to it does two things: it shows these are
*named, catalogued* techniques (not lab inventions), and it gives defenders a shared
vocabulary to build detections around.

| Lab action | ATT&CK tactic | Technique (ID) |
| --- | --- | --- |
| `recon`, any register read | Discovery / Collection | Remote System Information Discovery (T0888), Point & Tag Identification (T0861), Monitor Process State (T0801), Theft of Operational Information (T0882) |
| Reaching the port (exposed overlay) | Initial Access / C2 | Internet Accessible Device (T0883), Commonly Used Port (T0885), Standard Application Layer Protocol (T0869) |
| `killswitch`, `vfd-stop`, `mvhr-stop`, `ups-kill`, `evse-stop` | Inhibit Response Function → Impact | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |
| `cap`, `evse-throttle` (throttle) | Impair Process Control → Impact | Modify Parameter (T0836) → Loss of Productivity and Revenue (T0828) |
| `overvolt`, `disable-protection`, `mvhr-frost-off`, zero the VFD/compressor dwell | Inhibit Response Function → Impact | Modify Parameter (T0836) → Loss of Protection (T0837) |
| `scald`, `legionella`, `vfd-overpressure`, `compressor-abuse`, `evse-overload` | Impair Process Control → Impact | Modify Parameter (T0836), Manipulation of Control (T0831) → Damage to Property (T0879), Loss of Safety (T0880) |
| `meter-spoof`, `meter-overbill`, `meter-blackout` | Impair Process Control | Spoof Reporting Message (T0856), Modify Parameter (T0836) → Manipulation of Control (T0831) *(of the HEMS)* |
| SG Ready hijack (`freeze`, forced ordered) | Impair Process Control | Unauthorized Command Message (T0855), Manipulation of Control (T0831) |
| `ups-silence` | Inhibit Response Function | Alarm Suppression (T0878) |
| `ups-drain` | Inhibit Response Function → Impact | Modify Parameter (T0836) → Loss of Availability (T0826) *(deferred to the next outage)* |

> ATT&CK is a living framework; technique IDs and names should be checked against the
> current [ICS matrix](https://attack.mitre.org/matrices/ics/) before you cite them
> elsewhere. The per-attack chapter [06](06-attacks.md) repeats the relevant ID with each
> scenario.

## Attack trees

The same surface, organized by **what the attacker wants**. Each leaf is a specific
unauthenticated write or read already enumerated in [04](04-attack-surface.md).

### Goal — cut comfort / availability

- stop a device → `mvhr-stop` · `vfd-stop` · `ups-kill` · `killswitch` · `evse-stop`
- force the heating off → `freeze` (off/SG blocked)
- throttle generation → `cap`
- slow EV charging to a trickle → `evse-throttle`

### Goal — endanger safety (physical harm)

- scald at the tap → raise DHW setpoint (`scald`)
- bacterial growth → lower DHW / disable Legionella (`legionella`, `disable-protection`)
- frozen pipes / iced core → disable frost protection (`disable-protection`, `mvhr-frost-off`)
- burst plumbing → dead-head the pump (`vfd-overpressure`)
- overload the EV supply → defeat load management + raise the current limit, tripping the breaker (`evse-overload`)
- remove backup power → `ups-drain` (then any outage) · `ups-kill`

### Goal — financial / metering fraud

- mis-scale every reading → corrupt CT ratio (`meter-overbill`, `meter-blackout`)
- waste PV surplus / over-import → fabricate meter export, hijack HEMS (`meter-spoof`)

### Goal — stay hidden while doing the above

- mute the warning → `ups-silence` (Alarm Suppression)
- lie to the sensor so the dashboard looks normal → `meter-spoof` (the gateway *does*
  cross-check and warns, but the HEMS acts anyway — see the rating below)

## Consequence rating

A qualitative likelihood × impact, where **likelihood is "given the port is reachable"** —
because once it is, every technique above is a single unauthenticated request.

| Scenario family | Likelihood (if exposed) | Impact |
| --- | --- | --- |
| Recon / disclosure | Certain | Low directly; high as an enabler |
| Availability (stop / kill / throttle) | Certain | Medium–High (comfort, data loss, downstream load) |
| Metering fraud (CT ratio, offset) | Certain | Medium (financial, wasted surplus) + erodes trust in automation |
| Protection disabled (frost, Legionella, trips, dwell) | Certain | High — **safety**, and often silent |
| Direct safety (scald, overpressure) | Certain | High — **safety-of-life / property damage** |
| Backup-power drain (deferred) | Certain | High — fails exactly when needed |

Two themes fall out of the rating:

- **Likelihood is binary.** There is no "hard" vs "easy" exploit here — there is only
  *reachable* vs *not*. That is why [07 · Mitigations](07-mitigations.md) puts
  "keep the port off hostile networks" first and everything else second.
- **Detection is not mitigation.** The gateway cross-checks the meter against the inverter
  and the HMI shows a **tamper warning** — yet the HEMS still acts on the lie. A control you
  can *see* but that nothing is wired to *stop on* does not reduce impact; it only tells you,
  afterward, what happened.

## Takeaways

- The model's core: **network location is treated as authorization** — break that and there
  is no second line.
- **STRIDE** lands across the board, and the absence of *Elevation of Privilege* is the
  tell: there are no privileges because every reachable client already has full control.
- The lab's actions are **named ATT&CK for ICS techniques** (T0855, T0836, T0856, T0878,
  T0837, T0880 …), not novelties.
- **Likelihood is binary** (reachable or not) and several outcomes are **safety-of-life**,
  which is why exposure — not exploit sophistication — is the risk driver.
- **Detection ≠ mitigation**: a warning nothing acts on does not lower impact.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
