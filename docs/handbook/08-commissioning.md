# 08 · Commissioning & acceptance

A real ICS isn't *written*, it's *installed and accepted* — built, wired together, dropped
into its target environment, and signed off at each stage against what was promised. This
chapter walks that chain the way a system integrator would, and shows how to run **this lab
as a stand-in for each stage** so you can practise the process end to end. It is the
"installation" piece of the suite, and it closes the loop: the controls from
[07 · Mitigations](07-mitigations.md) only count if acceptance actually *checks* them.

## The acceptance chain

Industrial projects move through three gates, each answering a different question and each
run in a different place:

| Gate | Question it answers | Where | In this lab |
| --- | --- | --- | --- |
| **FAT** — Factory Acceptance Test | Is the build correct against spec, *before* it ships? | Supplier's bench | `uv run pytest` · `ruff` · a clean local bring-up |
| **SIT** — System Integration Test | Do the components work *together*? | Integration rig | All PLCs + gateway + HMI up, telemetry flowing, HEMS acting, controls writing through |
| **SAT** — Site Acceptance Test | Does it behave in the *real target environment*? | On site | The Docker topology — segmentation holding (secure) vs. failing (exposed overlay) |

The order matters: you don't discover an integration fault on site that a SIT should have
caught, and you don't integrate a component that failed its FAT. Each gate assumes the one
before it passed.

## Running the lab as each stage

### FAT — the bench

Everything the supplier can verify without the rest of the system. Here that's the unit
tests and the linters:

```bash
uv run pytest        # device simulations, control/safety logic, HEMS
uv run ruff check .  # style + correctness lint
uv run ruff format   # formatting
```

**Good looks like:** the suite is green (device sims behave, safety clamps clamp, the HEMS
writes SG Ready on a PV surplus) and ruff is clean. A red test here is a build defect — it
never leaves the bench.

### SIT — the integration rig

Bring the whole system up together and confirm the parts actually talk:

```bash
docker compose up --build
```

Open **<http://localhost:8000>** and check each integration point:

- **Devices view** lists all seven PLCs with live state — the gateway is polling every device.
- **Monitoring view** shows power-flow charts updating — telemetry is decoded and flowing.
- **Config view** controls write through — change a setpoint and watch the device react.
- The **HEMS** nudges the heat pump's SG Ready state when the PV surplus crosses the
  threshold — the automation is wired and acting.

**Good looks like:** no gaps in the device list, charts moving, a control change visibly
landing on a device. A device that polls but won't accept writes, or telemetry that decodes
wrong, is an integration fault — caught *here*, not on site.

### SAT — the site

Verify the system in the environment it will actually run in. For this lab the "site" is the
Docker network topology, and the acceptance criterion is **segmentation**
([03 · Architecture](03-architecture.md#network-topology)):

```bash
# Secure topology — field devices isolated on field_net
docker compose up --build
docker compose run --rm attacker pwn-attacker --host plc --port 502 recon
```

**Good looks like:** that recon **fails** — the attacker can't route to the PLC. Then prove
the failure mode is real, don't just assume it:

```bash
# Exposed overlay — "we put Modbus on the internet"
docker compose -f docker-compose.yml -f docker-compose.exposed.yml up --build
docker compose -f docker-compose.yml -f docker-compose.exposed.yml \
  run --rm attacker pwn-attacker --host plc --port 502 recon
```

Now recon **succeeds** and the attacks from [06 · The attacks](06-attacks.md) all land. The
difference between those two runs *is* the site acceptance result: the secure topology is the
one you accept; the exposed overlay is the one you reject.

> **Tip.** For a quicker demo, open the **attacker terminal** at
> <http://localhost:1337> (served by the attacker container): `pwn-modbus <ip>` then
> `run <device> <command>` or `path <device>`, watching the HMI at <http://localhost:8000>.
> It drives the same `pwn-attacker` scenarios, and it too fails without the exposed overlay.

## Security acceptance (the part usually skipped)

Functional acceptance asks "does it work?" Security acceptance asks "does it *only* do what
it should?" — and it is routinely dropped because the system works fine without it. That gap
is exactly how an exposed `502` ships.

Treat these as **pass/fail acceptance criteria**, not afterthoughts:

- **No unauthenticated control port is reachable from any untrusted network.** Verify by
  trying — the SAT recon above is the test. "We didn't forward it" is a claim; a failed
  connection is evidence.
- **Only the gateway can reach the field devices.** One conduit, nothing lateral
  ([07 · Mitigations](07-mitigations.md)).
- **Defaults were changed** and every on-device safety limit the gear offers is **on**.
- **Remote access is brokered** (VPN/jump host), never a standing port-forward.
- **As-built documentation exists**: a record of what is reachable from where — the actual
  topology, not the one from the proposal. If nobody can say what's exposed, that's a fail.

Scan your own perimeter (Shodan/Censys, see the [link gallery](links.md#tooling-defensive--research))
as part of sign-off, so the first person to find an exposed port isn't an attacker.

## Handover for homes & small vendors

The commissioning chain above is what a disciplined integrator does; most home and
small-vendor installs get none of it ([02 · Private sector](02-private-sector.md)). The
minimum an installer should leave the owner — in writing, not in their head — is a short
handover pack:

- **A network diagram** — what's connected to what, and which box reaches the field devices.
- **An exposed-surface note** — what, if anything, is reachable from the internet, and why.
- **A remote-access policy** — how the installer (and the owner) get in from outside, and how
  that access is revoked.
- **A restore procedure** — how to return every device to safe defaults after a fault or a
  tamper (the lab's `restore` / `hp-restore` commands are the toy version of this).

If the owner can hand that pack to the next installer, security survives the change of hands.
If it lives only in one technician's memory, it doesn't.

## Takeaways

- Acceptance is **three gates** — FAT (build correct), SIT (parts integrate), SAT (behaves on
  site) — each assuming the one before it passed; this lab can stand in for all three.
- **Good looks like** a concrete, checkable state at each gate: green tests, a live HMI with
  controls landing, and segmentation that provably blocks the attacker.
- **Security acceptance is a gate too** — prove the control port is unreachable by *trying to
  reach it*; a claim isn't evidence.
- A system with no **as-built documentation** of what's reachable has failed security
  acceptance even if every feature works.
- For homes and small vendors, the whole chain collapses to one deliverable that matters: a
  written **handover pack** the owner can pass on.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
