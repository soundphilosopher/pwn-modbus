# 06 · The attacks

This is the deep dive: every attack the lab ships, what it actually writes, what you see on
the HMI, the real-world consequence, and the [ATT&CK for ICS](05-threat-model.md#mitre-attck-for-ics-mapping)
technique it maps to. It builds on the [attack surface](04-attack-surface.md) (the registers)
and the [threat model](05-threat-model.md) (the framing). Defenses are summarized per device
and treated in full in [07 · Mitigations](07-mitigations.md).

**The template.** Each device has a table with these columns:

> **Attack** · **Registers written** · **Observable effect (HMI + fault flags)** ·
> **Consequence** · **ATT&CK technique**

Two facts hold for *all* of them and are not repeated each time:

- **No exploit, no credential — just TCP.** Every row is a plain Modbus read or write. The
  only precondition is reachability ([03](03-architecture.md)).
- **Every attack has a `*-restore`** that writes the safe defaults back, so you can run the
  lab repeatedly.

One encoding to keep handy — **SG Ready** is two bits (`SG1`,`SG2`): `1,0` = **blocked**,
`0,0` = normal, `0,1` = **encouraged**, `1,1` = **ordered**.

## Reconnaissance (any device)

`recon` / `*-dump` open one connection and read the whole register map: identity
(manufacturer, model, serial, firmware), live telemetry, and every setpoint. No write, no
trace.

- **Consequence:** confidentiality breach + a complete targeting aid — you now know exactly
  what the device is and how to drive it.
- **ATT&CK:** Remote System Information Discovery (T0888), Point & Tag Identification
  (T0861), Monitor Process State (T0801), Theft of Operational Information (T0882).

## Solar inverter

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `killswitch` | `Ctl_Conn = 0` | state → disconnected, AC power → 0 | Generation stops instantly | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |
| `cap --pct N` | `Ctl_WMaxLim_Ena = 1`, `Ctl_WMaxLimPct = N` | output throttled to N % | Lost generation / revenue | Modify Parameter (T0836) → Loss of Productivity and Revenue (T0828) |
| `overvolt` | `Set_VMax` (default 210 V) | over-voltage trip setpoint moves | A **grid-protection** limit misconfigured — nuisance trips, or protection defeated during a real surge | Modify Parameter (T0836) → Loss of Protection (T0837) |

**Nuance.** `overvolt` is the instructive one: it doesn't "do damage," it edits the
inverter's own safety boundary. Lowered, the inverter trips at normal voltage (a DoS);
raised, it keeps pushing when it should disconnect (a grid hazard). At fleet scale, moving
many inverters' trips is a stability concern ([02](02-private-sector.md)).

## Heat pump

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `freeze` | `OnOff = 0`, `SG1 = 1`, `SG2 = 0` (blocked) | compressor off, SG → blocked | Heating off in winter → **frost risk** to the building | T0855 / Modify Parameter (T0836) → Loss of Availability (T0826), Loss of Protection (T0837) |
| `scald --temp T` | `Set_DHW = T` (default 70 °C; safe ≤ 60) | DHW setpoint climbs | **Scald** at the tap | Modify Parameter (T0836) → Loss of Safety (T0880) |
| `legionella --temp T` | `Set_DHW = T` (default 45 °C), `Legion_Ena = 0` | DHW setpoint drops, Legionella cycle off | Tank sits in the **bacterial-growth** band | Modify Parameter (T0836) → Loss of Safety (T0880) |
| `disable-protection` | `Frost_Ena = 0`, `Legion_Ena = 0` | protections off (no immediate visible change) | Both safety cycles silently removed | Modify Parameter (T0836) → Loss of Protection (T0837) |
| `compressor-abuse` | `MinCycle_s = 0`, `Set_DHW = 65`, `Set_Room = 30`, `SG1 = 1`, `SG2 = 1` (ordered) | dwell removed, forced run at max | Short-cycling + overrun → **mechanical wear/damage** | Modify Parameter (T0836), Manipulation of Control (T0831) → Damage to Property (T0879) |

**Nuance.** `disable-protection` is the quiet one — nothing on the dashboard changes, which
is exactly why it's dangerous: the hazard only appears later (a cold snap, a stagnant tank).

## Grid meter — attacking the automation

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `meter-spoof --export-w W` | `P_Offset = −W` (default 8000) | meter reports export that isn't there; gateway raises a **tamper warning** | **HEMS** boosts the heat pump on a lie | Spoof Reporting Message (T0856) → Manipulation of Control (T0831) |
| `meter-overbill --factor F` | `CT_Ratio = F` (default 2.0) | every power/energy reading scaled ×F | Systematic **metering fraud** | Modify Parameter (T0836) |
| `meter-blackout` | `CT_Ratio = 0` | meter reports ≈ 0 | Real export hidden, surplus wasted | Modify Parameter (T0836), Spoof Reporting Message (T0856) |

**Nuance.** The meter is the clearest "lie to a **sensor** to move a different device" case.
The gateway cross-checks the meter against the inverter and shows a tamper warning — so the
lie is *observable* — but the naive HEMS still acts on it. That gap (**detection ≠
mitigation**) is the whole point; see [05 · consequence rating](05-threat-model.md#consequence-rating).

## Ventilation (MVHR)

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `mvhr-stop` | `OnOff = 0` | fans stop; CO₂ gauge walks green→red; `CO2_HIGH` flag | Indoor air into the headache/drowsiness range | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |
| `mvhr-overspeed --level N` | `OnOff = 1`, `Mode = MANUAL`, `FanLevel = N` (default 200) | fans past rating; `FAN_OVERSPEED` flag | Noise, wear, and winter heat thrown away | Modify Parameter (T0836) → Loss of Protection (T0837) |
| `mvhr-frost-off` | `Frost_Ena = 0` | in a cold snap: `FROST_RISK`, heat-recovery collapses | Exchanger **ices up**, airflow blocks | Modify Parameter (T0836) → Loss of Protection (T0837) |

## Water pump (VFD)

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `vfd-overpressure --freq F` | `Freq_Max = F`, `RunStop = 1`, `Mode = MANUAL`, `Freq_Set = F` (default 70 Hz) | pressure gauge red; `OVERPRESSURE` / `DEADHEAD` flags | Pump dead-heads → **plumbing can burst** | Modify Parameter (T0836), Manipulation of Control (T0831) → Damage to Property (T0879) |
| `vfd-shortcycle` | `MinRun_s = 0`, `RunStop = 1`, `Mode = AUTO` | motor starts/stops rapidly; `SHORT_CYCLE` flag | Accelerated **drive/motor wear** | Modify Parameter (T0836) → Loss of Protection (T0837) |
| `vfd-stop` | `RunStop = 0` | pump stops, pressure → 0 | Water supply cut | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |

**Nuance.** `vfd-overpressure` lifts the **frequency ceiling** *first* (past the motor's
50 Hz rating), then commands that speed — the ceiling is a protection setpoint, so the attack
is "disable the limit, then exceed it."

## Backup power (UPS)

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `ups-kill` | `Output_Ena = 0` | status → `OUTPUT_OFF`, output V → 0 | Protected load loses power **now**, mains or not | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |
| `ups-drain` | `Charger_Ena = 0`, `SelfTest = 1` | status → `ON_BATTERY`; `CHARGER_OFF` → `LOW_BATTERY`; charge falls | Battery empties; the **next** outage drops the load with no warning | Modify Parameter (T0836) → Loss of Availability (T0826, deferred) |
| `ups-silence` | `Alarm_Ena = 0` | alarm muted (flags still read over Modbus) | On-/low-battery conditions make no sound | Alarm Suppression (T0878) |

**Nuance.** `ups-drain` + `ups-silence` compose into a patient attack: empty the battery
quietly, mute the warning, and the failure only manifests during a real power cut — long
after the attacker is gone.

## EV charger (EVSE) — attacking load management

| Attack | Registers written | Observable effect | Consequence | ATT&CK |
| --- | --- | --- | --- | --- |
| `evse-overload` | `DLM_Ena = 0`, `ChargeEnable = 1`, `Cur_Set = Cur_HwMax` (the cable rating, default 32 A) | current climbs past the supply budget; `OVERLOAD` / `DLM_DEFEATED`, then `BREAKER_TRIP` → state `FAULT`, power → 0 | Supply **overloaded**; the upstream breaker trips, dropping charging **and whatever shares that circuit** | Modify Parameter (T0836), Manipulation of Control (T0831) → Loss of Protection (T0837), Damage to Property (T0879) |
| `evse-throttle --amps A` | `ChargeEnable = 1`, `Cur_Set = A` (default 6) | charging power collapses to a trickle | Car **not charged** when it's needed | Modify Parameter (T0836) → Loss of Availability (T0826), Loss of Productivity (T0828) |
| `evse-stop` | `ChargeEnable = 0` | state → `SUSPENDED`, power → 0 | Car never charges | Unauthorized Command Message (T0855) → Loss of Availability (T0826) |

**Nuance.** `evse-overload` is the EV analogue of `vfd-overpressure` and `overvolt`: it
defeats a **protective automation** — dynamic load management (DLM), the feature that keeps
the car's draw under the main fuse — *and then* commands the current past the connection's
budget. "Disable the limit, then exceed it," again. Because the trip is a real breaker, the
impact isn't contained to the car: everything downstream of that breaker goes with it.

## The common thread

Read every device's "Registers written" column together and the pattern is stark: almost every
attack is a **`Modify Parameter`** or an **`Unauthorized Command Message`** — the two most
basic things Modbus was built to do, aimed at a register that was never meant to be reachable
by a stranger. The sophistication is zero; the consequences run to safety-of-life. That
asymmetry is the argument of the whole handbook.

So what stops them? Not cleverness on the device — the protocol can't tell the attacker from
the operator ([03](03-architecture.md)). What stops them is **reachability**: keep the port
off hostile networks, segment, and broker control. That is [07 · Mitigations](07-mitigations.md).

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
