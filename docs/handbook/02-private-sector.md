# 02 · OT/ICS in the private & small-vendor sector

Almost everything written about ICS security assumes a refinery, a water utility, or a
factory floor — big plants with OT engineers, a security budget, and a Level 3.5 DMZ. This
chapter is about the part nobody writes about: the industrial control systems that have
quietly moved into **homes** and into the hands of **one- and two-person installers**,
usually with none of the segmentation a plant takes for granted. It is the reason this lab
exists.

The uncomfortable summary: a modern house now runs real field devices, speaking real
industrial protocols, on a flat network, maintained by a small vendor over a remote-access
link — and it inherits every weakness of [01 · the primer](01-ot-ics-primer.md) with almost
none of the controls a plant would wrap around them.

## "Shadow OT" at home

Walk through the energy system of a reasonably modern home and count the controllers:

- a **PV inverter** and often **battery storage**,
- an **EV charger**,
- a **heat pump** (air- or ground-source),
- a **grid / connection energy meter**,
- **ventilation** with heat recovery (**MVHR**),
- circulation and pressure-boost **pumps** on **VFDs**,
- a **UPS** backing the network, the NVR, or the heating controls.

That is not a hypothetical list — it is exactly the set of devices this lab simulates. Every
one of them is a **PLC** in all but name: a small computer running a control loop and
exposing a register map. And a growing share of them speak **Modbus/TCP** on the home LAN,
precisely so that a local **home-energy manager (HEMS)** can read generation and load and
coordinate them — the same role the gateway + HEMS play here. Others speak **BACnet**/
**KNX** (building automation) or simply tunnel everything to a **vendor cloud**.

Why does this gear end up reachable by an attacker? Rarely through a decision — almost
always through convenience:

- **Port-forwards "just for monitoring."** The owner wants to see the inverter from their
  phone, so port 502 (or a vendor app's port) gets forwarded on the router. Now the whole
  internet can reach it.
- **Cloud-bridge boxes.** A little gateway appliance connects the installation to a vendor
  cloud and, in doing so, bridges the LAN-side Modbus to the internet.
- **Installer remote access.** A remote-maintenance tunnel (VPN, TeamViewer-style tool, or a
  manufacturer portal) is left permanently on so the installer can "pop in" for support.
- **Flat networks.** One Wi-Fi/LAN, no VLANs, no firewall between the laptop that got
  phished and the heat pump's Modbus port.

None of these are exotic. They are the default way these systems get set up, and each one
turns the "isolated field network" assumption — the only thing protecting an
unauthenticated protocol — into a polite fiction. The `docker-compose.exposed.yml` overlay
in this lab models exactly this moment: the devices are the same, one network boundary is
removed, and suddenly the attacks land.

## The small-vendor / installer reality

The other half of the story is *who installs and maintains* all this. Not a plant's OT
department — a **small integrator**: a handful of people who size and commission PV +
heat-pump + HEMS systems across dozens or hundreds of homes.

For good, practical reasons, their deployments tend to share a profile:

- **Default settings.** Default credentials where any exist, default ports, factory register
  maps — because changing them is friction and "it works."
- **Standing remote access.** Every site keeps a remote-maintenance path open so support
  doesn't require a van. Convenient, and a permanent inbound door.
- **One template, many homes.** The same configuration, the same tooling, the same
  credentials rolled out across the whole customer base.

That last point is where private-sector OT quietly becomes a *fleet* problem. A plant
attack compromises one site. But **one installer's exposed maintenance gateway, or one
reused credential, can reach every home they've touched** — and because these are *energy*
devices, the aggregate matters. This is supply-chain-of-trust risk at micro scale: the
homeowner trusts the installer, the installer trusts their tooling and the vendor cloud, and
an attacker who breaks any link inherits control of a lot of physical equipment at once.

Nothing here requires the installer to be careless. It is the *structure* — shared config,
standing access, unauthenticated field protocols — that concentrates the risk.

## Why the Purdue model mostly doesn't apply

[01 · The primer](01-ot-ics-primer.md) introduced the **Purdue model**, with its tidy
Levels 0–5 and a DMZ brokering OT from IT. A house breaks almost every assumption behind it:

- **The network is flat.** There is no Level 2/3 hierarchy — at best there's an "IoT VLAN,"
  which is a single boundary, not a layered one.
- **Data flows cloud-first, not up the ladder.** A smart device typically talks *straight
  out* to a vendor cloud and back, skipping the supervisory layers entirely. Purdue's whole
  rule — never leapfrog a level — is inverted by design.
- **There is no DMZ and no OT staff.** The Level 3.5 broker that makes Purdue a *security*
  model simply isn't there, and nobody is paid to notice.

So Purdue is the wrong ruler for a home — but the *instinct* behind it is still right, and
its modern successor fits much better. **IEC 62443 zones & conduits** (also from the primer)
asks only that you group assets by risk and broker every crossing. A house genuinely has
assets of very different risk — a PV inverter versus the family laptops — that belong in
different zones, with one gateway as the single brokered conduit between them. That is an
achievable target for a home or a small vendor, and it is how this lab is segmented; see
[03 · Architecture](03-architecture.md) and the defenses in
[07 · Mitigations](07-mitigations.md).

Where something *more* Purdue-like does reappear is at the top of this sector: larger
**smart buildings** and **commercial PV** run real building-automation systems (**BAS**,
over BACnet/KNX) with a supervisory tier and sometimes a historian. The closer you get to a
building, the more the plant model applies; the closer to a single dwelling, the less.

## What's actually at stake

It is tempting to wave this off as low-stakes — "so someone turns my heating down." The lab
exists to show that the consequences run from the merely expensive to genuine
**safety-of-life**. The full mechanics are in [06 · The attacks](06-attacks.md); the point
here is the *kind* of harm:

- **Comfort and money.** Switch the heating off, stop the ventilation, throttle the
  inverter. Or, more insidiously, commit **metering fraud** by corrupting the meter's
  calibration so every reading is wrong from then on.
- **Safety.** This is the part that distinguishes OT from IT. Driving a hot-water setpoint
  up **scalds** at the tap; dropping it (or disabling the **Legionella** cycle) leaves the
  tank in the bacterial-growth range; disabling **frost protection** in winter risks burst
  pipes and an iced ventilation core; dead-heading a pump drives **overpressure** into the
  plumbing; defeating an **EV charger's** load management overloads the supply and trips the
  breaker; and killing or draining a **UPS** removes the backup power from whatever
  depended on it. These are physical outcomes, reached over an unauthenticated wire.
- **Aggregate / grid effects.** Individually small, collectively not. **SG Ready** and
  inverter curtailment are demand-response levers; hijacked across a *fleet* of homes — the
  installer-scale risk above — coordinated manipulation of many inverters or heat pumps is a
  grid-stability concern, not just a comfort one. [05 · Threat model](05-threat-model.md)
  rates these consequences.

## Real-world exposure

Is any of this real, or just a lab? Two reality checks:

- **The devices are already on the internet.** Search engines like **Shodan** and
  **Censys** continuously index internet-reachable services, including Modbus on port 502
  and a long tail of inverter, building-automation and energy-management interfaces. You can
  (and should) use them to check *your own* perimeter. Sources and tooling are in the
  [link gallery](links.md).
- **Small-utility and building intrusions have happened.** The 2021 **Oldsmar** water-
  treatment incident — a remote actor reaching a small facility's controls through a
  left-open remote-access tool — is the canonical "small operator, big consequence" case,
  and its shape (standing remote access, flat trust, no segmentation) is exactly the
  private-sector profile above. See the [case studies](links.md#incidents--case-studies-why-this-matters).

None of this requires a nation-state or a novel exploit. It requires an unauthenticated
device, a convenient shortcut that exposed it, and someone who can open a TCP connection —
which is the entire premise the rest of this handbook unpacks.

## Takeaways

- The modern home is **shadow OT**: real field devices, real industrial protocols, on a
  flat network — the same seven device types this lab simulates.
- Exposure usually comes from **convenience** (port-forwards, cloud bridges, standing
  installer access), not a decision.
- Small installers turn this into a **fleet** problem: shared config and standing access
  mean one weak link reaches many homes.
- **Purdue doesn't fit a house; 62443 zones & conduits does** — and is an achievable target
  even for a small vendor.
- The stakes include real **safety** outcomes (scald, Legionella, frost, overpressure, loss
  of backup power), not just comfort and bills.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
