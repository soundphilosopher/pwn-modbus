# 08 · Commissioning & acceptance

> **Status: skeleton.** Outline and section intents are in place; prose to follow.

What this chapter covers: how an ICS like this one is *installed and accepted* in the real
world — and how to run the lab as a stand-in for each stage. This is the "installation"
piece of the suite.

## The acceptance chain

- **FAT — Factory Acceptance Test.** Verify the build against spec before it ships / is
  deployed. In the lab: `uv run pytest`, `ruff`, a clean local bring-up.
- **SIT — System Integration Test.** Verify the components work *together*. In the lab:
  all PLCs + gateway + HMI up, telemetry flowing, HEMS acting, controls writing through.
- **SAT — Site Acceptance Test.** Verify in the real target environment. In the lab: the
  Docker topology, segmentation behaving (secure vs exposed overlay).

## Running the lab as each stage

- FAT checklist → test + lint commands.
- SIT checklist → the full `docker compose up` bring-up and what "good" looks like on the
  HMI.
- SAT checklist → secure topology blocks the attacker; exposed overlay demonstrates the
  failure. Cross-link [03 · Architecture](03-architecture.md).

## Security acceptance (the part usually skipped)

- Treat segmentation and "no exposed `502`" as **acceptance criteria**, not afterthoughts.
- A short security-acceptance checklist tied to [07 · Mitigations](07-mitigations.md).
- As-built documentation: record what is reachable from where.

## Handover for homes & small vendors

- What an installer should leave the owner: network diagram, exposed-surface note,
  remote-access policy, restore procedure.

---
[← Handbook index](../README.md) · [Glossary](glossary.md) · [Links](links.md)
