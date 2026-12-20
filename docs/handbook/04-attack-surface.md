# 04 · Attack surface

The **attack surface** is everything an attacker can reach and act on — *before* we talk
about any specific exploit. This chapter enumerates it: the interfaces that are exposed, the
registers each device offers, and what makes a given register dangerous. The exploits that
turn this surface into impact are in [06 · The attacks](06-attacks.md); the structured
"who/why" is in [05 · Threat model](05-threat-model.md).

Keep one distinction from [03 · Architecture](03-architecture.md) in mind throughout: there
are **two** ways in, and they are not the same size. The gateway's REST API is a small,
*validated* door; raw Modbus is the whole house with the back wall missing.

## By interface

### Modbus/TCP — port 502 (the real surface)

This is where it all happens. Modbus has **no authentication, no authorization, and no
encryption**, so the surface is simply *every register on every device reachable over TCP*.
Concretely, an attacker who can open a connection can use:

- **Read holding registers (FC `0x03`)** — read any telemetry, identity string, or
  setpoint. A confidentiality breach and a targeting aid in one.
- **Write single / multiple registers (FC `0x06` / `0x10`)** — write any **holding**
  register: setpoints, modes, enables, calibration.

There is no session, no login, no rate limit, and no record of who sent a request. The only
thing gating this surface is **network reachability** — which is exactly what the
`exposed.yml` overlay removes.

### Gateway REST / WebSocket — port 8001 (a smaller, validated surface)

The gateway exposes `/telemetry` (read), `/health`, and `/config` (write). The `/config`
path is **narrower than Modbus on purpose**: it accepts only known fields, coerces types,
and range-checks values (a bad setpoint is rejected). So an attacker limited to the gateway
API has a far smaller surface than one on the Modbus wire.

The catch: in the exposed scenario the attacker **skips the gateway entirely** and writes
Modbus directly, so the gateway's validation never runs. The REST surface matters for
defenders (it is where you *could* enforce policy — see
[07 · Mitigations](07-mitigations.md)), not as an attacker's easiest path.

### HMI — port 8000

The HMI serves the static dashboard and relays telemetry/config to the gateway. It holds no
secrets and makes no independent control decisions; it is not the interesting surface.

### Trust relationships (the surface between devices)

Not all surface is a port. The **HEMS** automation *trusts the grid meter's reading* to
decide when there is PV surplus. That trust is itself attackable: a lie written to the meter
moves the heat pump, without the attacker ever touching the heat pump. The gateway adds one
mitigating cross-check (meter vs inverter) — covered under the meter below.

## By device

Each PLC exposes **read-only telemetry + identity** (always useful for recon and
confidentiality) and a set of **writable holding registers** (the dangerous part). The
tables below list the writable controls and the worst-case effect of a malicious write; the
exploits that reach those worst cases are in [06](06-attacks.md).

### Solar inverter (SunSpec)

| Writable control | Worst-case effect of a malicious write |
| --- | --- |
| Connect / disconnect | Stop generation instantly (availability). |
| Power-limit enable + % | Throttle output to near zero. |
| Over-/under-voltage trip, over-frequency trip | Move the device's **own protection** limits — disable or mis-trip. |
| Max power (W) | Corrupt the rated ceiling. |

Read side: identity (`"SunS"`, manufacturer/model/serial), AC power/voltage/frequency,
energy. Enough to fingerprint the exact device.

### Heat pump

| Writable control | Worst-case effect |
| --- | --- |
| On/off, operating mode | Force the heating off (comfort + **frost** risk in winter). |
| Target room / flow setpoints | Drive the building hot or cold. |
| Hot-water (DHW) setpoint | Too high → **scald** at the tap; too low → **Legionella** growth range. |
| SG Ready (SG1/SG2) | Force **blocked** (off) or **ordered** (run at max); hijack the energy logic. |
| Frost protection enable + threshold | Disable freeze protection silently. |
| Legionella cycle enable + target | Disable the bacterial-kill cycle silently. |
| Min compressor on/off dwell | Remove anti-short-cycle protection → mechanical wear. |

### Grid meter

| Writable control | Worst-case effect |
| --- | --- |
| **CT ratio** (calibration) | Scale **every** reading — systematic over-/under-reporting (metering fraud) or report ≈0. |
| **Power offset** | Fabricate import/export that isn't there — fool the **HEMS** into acting on a lie. |

The meter is the clearest example of a **sensor** as attack surface: the registers aren't an
actuator, yet corrupting them moves a different device. The gateway cross-checks the meter's
reported export against what the inverter and loads imply and raises a **tamper warning** on
disagreement — so the lie is *observable*, but the naive HEMS still acts on it. Read side:
per-phase voltage, frequency, signed total power, energy import/export totals.

### MVHR (ventilation)

| Writable control | Worst-case effect |
| --- | --- |
| On/off | Stop ventilation → indoor **CO₂** climbs into the headache/drowsiness range. |
| Mode, fan level | Peg fans past rating (noise, wear, winter heat loss) or starve airflow. |
| CO₂ boost threshold | Defeat demand-controlled ventilation. |
| Summer bypass enable | Misuse the bypass. |
| Exchanger frost protection | Disable it → the core **ices up** in a cold snap, airflow blocks. |

Read side: supply/extract/outdoor/exhaust temps, CO₂, humidity, fan rpm, heat-recovery %,
filter status, fault flags.

### VFD (water pump)

| Writable control | Worst-case effect |
| --- | --- |
| Run / stop | Cut the water supply. |
| Mode, frequency setpoint | Force the motor to a chosen speed. |
| **Frequency ceiling** | Lift the cap past the motor's rating → run it over-speed. |
| Pressure setpoint | Drive pressure arbitrarily. |
| Min-run time (anti-short-cycle) | Zero it → the controller **short-cycles** the motor. |

Combine the ceiling + a closed system and you get **dead-heading** — pressure spikes toward
the shut-off head and plumbing can burst. Read side: frequency, motor speed/current/power,
pressure, flow, DC-bus, motor temperature, run state, fault flags.

### Backup power (UPS)

| Writable control | Worst-case effect |
| --- | --- |
| Output relay | Open it → cut power to the protected load **now**, mains or not. |
| Battery charger enable | Disable charging. |
| Battery self-test | Hold it on → run the load off the battery continuously. |
| Audible alarm enable | Mute the alarm → hide the condition from anyone nearby. |
| Low-battery threshold | Mis-tune when "low battery" is signalled. |

Charger-off + held self-test **drains** the battery, so the *next* real outage drops the
load with no warning — especially once the alarm is muted. Read side: input/output voltage &
frequency, load %, battery %, battery voltage/temperature, runtime, status, fault flags.

### EV charger (EVSE)

| Writable control | Worst-case effect |
| --- | --- |
| Charge enable | Clear it → the car never charges. |
| **Charging current limit** | Raise it past the supply budget → **overload** the connection; or pin it low → charge at a trickle. |
| **Dynamic load management (DLM) enable** | Disable it → the box no longer holds the car's draw under the main fuse. |
| Cable/connector current rating | Corrupt the physical ceiling the box clamps to. |
| Phase mode (1/3) | Force a phase configuration the installation isn't wired for. |

The dangerous pair is **DLM off + current limit up**: with load management defeated the box
draws over the connection's budget and the **upstream breaker trips**, taking down charging
and everything else on that circuit. Read side: supply voltage, charging current/power,
session & lifetime energy, vehicle state-of-charge, connector temperature, charger state,
fault flags.

## What makes a register dangerous

Reading the tables above, three properties recur — they are the lens
[05 · Threat model](05-threat-model.md) builds on:

- **Actuator vs sensor.** An *actuator* register (run/stop, output relay) has an obvious,
  immediate effect. A *sensor* register (the meter's calibration) looks harmless but is
  dangerous because something **downstream trusts it** — the lie travels.
- **Protection setpoints as weapons.** Many of the worst entries aren't "do damage"
  commands — they are the device's *own safety limits* (frost, Legionella, over-voltage
  trip, min-run dwell). Writing them turns the protection off, or inverts it into the hazard.
- **Clamp-able vs not.** Some malicious values can be bounded by on-device policy — the
  lab's `SAFETY_CLAMP` rejects out-of-range setpoints and restores protections. But a clamp
  does nothing for reads, for the kill-switch, or for the output relay, because the protocol
  is still unauthenticated. See [07 · Mitigations](07-mitigations.md).

## Reconnaissance

Before any write, an attacker reads. Because the field is unauthenticated, a single
connection yields the device's **identity** (manufacturer, model, serial, firmware), its
**live state**, and its **full register layout** — everything needed to know what you've
found and how to drive it. The SunSpec inverter is fingerprinted exactly the way the lab's
`recon` does it; the vendor-style devices give up the same information just as freely.

At internet scale this is not hypothetical: **Shodan** and **Censys** already index exposed
port 502 and a long tail of energy/building interfaces, so "reconnaissance" can mean
*someone else already scanned it*. Check your own perimeter — see the
[link gallery](links.md#tooling-defensive--research).

## Takeaways

- The real surface is **raw Modbus/TCP on 502**: read any register, write any holding
  register, no auth — gated only by **network reachability**.
- The gateway's REST `/config` is a **smaller, validated** surface; an attacker on the wire
  bypasses it.
- Every device exposes **telemetry + identity** (recon/confidentiality) and **writable
  controls** (the impact) — the per-device tables above.
- Danger comes from **sensors that others trust**, **protection setpoints used as weapons**,
  and values that **can't be clamped away** because the protocol has no identity.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
