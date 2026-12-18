# pwn-modbus handbook

Documentation for the lab — the *why* behind the running code: OT/ICS in the
**private and small-vendor sector**, the architecture, the attack surface, the
threat model, and a deep dive on each attack this lab performs.

This is the fourth piece of the suite:

1. **The running ICS** — the simulated PLCs, gateway and HMI ([project README](../README.md)).
2. **The installation** — commissioning and acceptance testing → [08 · Commissioning](handbook/08-commissioning.md).
3. **The attack surface** — what is exposed and how → [04 · Attack surface](handbook/04-attack-surface.md) · [06 · Attacks](handbook/06-attacks.md).
4. **The risk documentation** — this handbook.

> ⚠️ **Scope & ethics.** Everything here is educational and tied to *this lab's own*
> simulated devices. The attack write-ups explain risk so it can be defended against;
> they are not an operating manual for anyone else's equipment. Pointing these techniques
> at a system you do not own and have explicit permission to test is illegal.

## Contents

### Background

- [01 · OT/ICS primer](handbook/01-ot-ics-primer.md) — OT vs IT, the Purdue model, IEC 62443 zones & conduits.
- [02 · The private & small-vendor sector](handbook/02-private-sector.md) — who runs OT at home and in small shops, and the gear that speaks Modbus.

### This lab

- [03 · Architecture](handbook/03-architecture.md) — the lab mapped onto the reference models.
- [04 · Attack surface](handbook/04-attack-surface.md) — enumerated per device and interface.
- [05 · Threat model](handbook/05-threat-model.md) — STRIDE, MITRE ATT&CK for ICS, attack trees.
- [06 · The attacks](handbook/06-attacks.md) — a deep dive on each scenario, mapped to ATT&CK techniques.
- [07 · Mitigations](handbook/07-mitigations.md) — segmentation, authentication, detection, the device clamp.

### Operations

- [08 · Commissioning & acceptance](handbook/08-commissioning.md) — FAT → SIT → SAT.

### Reference

- [Glossary](handbook/glossary.md) — categorized terms.
- [Link gallery](handbook/links.md) — categorized, curated external resources.

## How this is organized

Each chapter stands alone and cross-links to the [glossary](handbook/glossary.md) for
terms and the [link gallery](handbook/links.md) for sources. Diagrams live in
[`assets/`](assets/); see [Diagrams & how they render](#diagrams) below for the editable
Excalidraw sources and the dark/light export convention.

## Diagrams

GitHub does **not** render `.excalidraw` files inline in Markdown — they are JSON scene
files. The convention here:

- The **editable source** is committed as `assets/<name>.excalidraw` (open it at
  [excalidraw.com](https://excalidraw.com) or in the VS Code extension).
- The **rendered image** is committed as SVG. Export with **"Embed scene"** on, so the
  SVG can be dragged back into Excalidraw and stays editable.
- For **dark/light** GitHub, export a **pair** — `<name>.light.svg` and `<name>.dark.svg`
  — and reference them with `<picture>` so each theme gets its own:

  ```html
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/architecture.dark.svg">
    <img alt="Lab architecture" src="assets/architecture.light.svg">
  </picture>
  ```

  Keep strokes and fills readable on both backgrounds (avoid pure-black or pure-white
  strokes), or let Excalidraw's dark-mode export handle the inversion for the `.dark.svg`.

See [`tools/diagrams/`](../tools/diagrams/) for the generator and the render recipe.

---
[Project README](../README.md) · [Glossary](handbook/glossary.md) · [Links](handbook/links.md)
