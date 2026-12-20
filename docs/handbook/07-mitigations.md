# 07 · Mitigations

[06 · The attacks](06-attacks.md) showed how little it takes to cause real harm. This
chapter is the answer: what actually reduces the risk, **ordered from the one that matters
most down to the ones that only help at the margins** — and, for each, what it does *not*
fix. The ordering is deliberate, because the [threat model](05-threat-model.md) showed that
**likelihood is binary**: reachable or not. So the controls that change reachability come
first, and everything else is defence in depth behind them.

## 1. Keep Modbus off hostile networks

This is the one that matters. Every attack in chapter 06 needs exactly one thing — a TCP
path to port 502 — so the single most effective control is to make sure that path doesn't
exist from anywhere untrusted.

- **No internet exposure. Ever.** Not behind a port-forward, not "just for monitoring," not
  "only my IP." A forwarded 502 is the whole attack surface handed to the internet.
- **Assume cloud bridges and vendor apps may expose it** ([02](02-private-sector.md)); treat
  any box that straddles the LAN and the internet as a potential door into the field network.
- **Check your own perimeter.** Search engines like **Shodan** and **Censys** already index
  exposed 502; use them against your own IPs to confirm you are *not* on the list. See the
  [link gallery](links.md#tooling-defensive--research).

*What it doesn't fix:* anyone already **inside** the trusted network (a phished laptop, a
compromised IoT gadget on flat Wi-Fi). That is what the next layer is for.

## 2. Segment the network (zones & conduits)

If an attacker does get a foothold on the LAN, segmentation decides whether they can reach
the heat pump from the laptop. The goal is the lab's `field_net`: **field devices reachable
only by their gateway, nothing else.**

- Put field devices on an **isolated OT segment** (VLAN + firewall rules), not the flat home
  network the TVs and phones live on.
- Allow exactly one conduit: **gateway → devices**. Deny lateral traffic between devices and
  from general LAN hosts.
- For remote access, require a **VPN or jump host** with real authentication — never a raw
  port-forward.

This is **IEC 62443 zones & conduits** in practice ([01 · primer](01-ot-ics-primer.md#iec-62443-zones--conduits)),
and it is exactly what the lab's secure compose topology models
([03 · architecture](03-architecture.md#network-topology)). The `exposed.yml` overlay is
what *removing* this layer looks like.

*What it doesn't fix:* a compromised gateway, or a legitimate conduit being abused. Harden
the one box that is allowed to talk to the field.

## 3. Broker and constrain control

The gateway is the single conduit, so it is the natural place to enforce policy — and the
place an attacker most wants to be.

- **Make it read-only where you only need monitoring.** A huge fraction of home/prosumer
  setups only ever *watch* the devices. If nothing needs to write, the gateway should refuse
  to. Remove the write path entirely rather than guard it.
- **Terminate control at something that authenticates.** Where writes are needed, require an
  authenticated operator and **validate ranges** there. The lab's REST `/config` already
  does the range-checking ([04 · attack surface](04-attack-surface.md#gateway-rest--websocket--port-8001-a-smaller-validated-surface));
  the gap is only that raw Modbus bypasses it — which is why layers 1–2 (keep the raw wire
  unreachable) must hold underneath.
- **Harden and monitor the gateway itself** — it is now the crown jewel.

## 4. Authenticated transport where it exists

The root cause is that Modbus has no identity. Where the equipment supports it, close that
directly:

- **Modbus/TCP Security** — the standardized TLS-with-client-certificates variant — or tunnel
  plain Modbus over **mTLS**/a VPN so the transport authenticates both ends.
- Prefer protocols that were designed with security, like **OPC UA**, for new build.

*The reality check:* most installed field gear — especially in homes — **cannot** do this.
The firmware is old, the device is cheap, the vendor has moved on. So authenticated transport
is the right long-term answer and the wrong thing to *rely* on today, which is why it sits
below segmentation, not above it. That gap is what the last on-device layer tries to cover.

## 5. Defence in depth on the device

Even an unauthenticated device can refuse to hurt itself. The lab models this with the
`SAFETY_CLAMP` flag (default **off**, so the attacks land; set `SAFETY_CLAMP=1` to see the
defensive variant). With it on, each device's control logic bounds what a write can do:

- **Solar** — clamps max power and the voltage/frequency trip setpoints back to a safe
  envelope.
- **Heat pump** — clamps the hot-water setpoint to a safe band, restores the minimum
  compressor dwell, and forces frost + Legionella protection back on.
- **Ventilation (MVHR)** — clamps fan level to ≤ 100 % and forces exchanger frost protection on.
- **Water pump (VFD)** — caps the frequency ceiling at the motor's rating, clamps the setpoint
  under it, and restores the minimum-run time.
- **Backup power (UPS)** — forces the charger and the audible alarm back on.

This genuinely defuses the *out-of-range* attacks — scald, overpressure, over-speed,
protection-disable, battery-drain-by-charger-off.

**What it does *not* fix — and this is the point:**

- **Confidentiality.** Reads still succeed; the device still gives up its identity, state and
  layout.
- **The kill commands.** Disconnecting the inverter, opening the UPS output relay, stopping
  the pump — these are *legitimate* commands with in-range values, so a clamp can't tell them
  from an operator's and won't block them.
- **The sensor lie.** The meter has **no clamp at all** — there is no "out-of-range" CT ratio
  to reject — so metering fraud and the HEMS-spoof survive it entirely.

A clamp is defence in depth, not a substitute for the layers above. The protocol is still
unauthenticated; the clamp just narrows the blast radius.

## 6. Detect & respond

If something does get through, you want to know — and have something *act* on it.

- The lab already **detects** one case: the gateway cross-checks the meter against the
  inverter and the HMI shows a **tamper warning** on disagreement. But nothing is wired to
  *stop* on it, so the HEMS acts on the lie anyway. That is the trap from
  [05 · threat model](05-threat-model.md#consequence-rating): **detection is not mitigation**
  unless a response is wired to it.
- Log and alert on the **control plane**, not just the process — unexpected writes, new
  clients on 502, setpoints changing outside operator action.
- Decide the response in advance (alert, fail to a safe state, revoke the conduit) and test
  it. A warning nobody sees at 3 a.m. is not a control.

## A practical checklist for homes & small vendors

Concrete, do-this-today, tied to the realities in [02 · private sector](02-private-sector.md):

### Homeowners / prosumers

- Don't forward port 502 (or vendor control ports). Check your router; check Shodan/Censys
  for your IP.
- Put energy/IoT devices on a separate VLAN or guest network, away from laptops and phones.
- Use the vendor's **read-only/monitoring** mode if one exists.
- Reach your system from outside via a **VPN**, never a port-forward.
- Ask your installer the questions below — and get the handover in writing.

### Installers / small integrators

- Ship with **no inbound exposure** by default; use outbound-only or VPN-brokered remote
  maintenance, not a standing port-forward.
- Don't reuse one credential/config across the whole fleet — that turns one breach into many
  ([02](02-private-sector.md)).
- Turn **on** every on-device safety clamp/limit the gear offers; change defaults.
- Leave the owner a short **handover**: network diagram, what's exposed, remote-access policy,
  and a restore procedure — the subject of [08 · commissioning](08-commissioning.md).

## Takeaways

- **Reachability is the risk driver**, so the controls are ordered by it: keep the wire
  unreachable, then segment, then broker control, then authenticate the transport, then clamp
  the device, then detect.
- Each layer has a clear **blind spot** — exposure control misses insiders, segmentation
  misses a compromised gateway, the clamp misses reads/kills/sensor-lies — which is why they
  stack rather than substitute.
- The device **clamp** narrows the blast radius of out-of-range writes but can't fix
  confidentiality, legitimate kill commands, or the meter lie.
- **Detection ≠ mitigation**: wire a response to every alert, or it isn't a control.
- For homes and small vendors, most of the win is **free and boring**: no port-forward, a
  separate VLAN, VPN for remote access, defaults changed, a written handover.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
