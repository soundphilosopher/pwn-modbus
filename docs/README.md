# pwn-modbus handbook

**The handbook now lives in the [project wiki](https://github.com/soundphilosopher/pwn-modbus/wiki).**

It is the *why* behind the running code: OT/ICS in the **private and small-vendor
sector**, the architecture, the attack surface, the threat model, and a deep dive on
each attack this lab performs.

> ⚠️ **Scope & ethics.** Everything there is educational and tied to *this lab's own*
> simulated devices. The attack write-ups explain risk so it can be defended against;
> they are not an operating manual for anyone else's equipment. Pointing these techniques
> at a system you do not own and have explicit permission to test is illegal.

## Read it

| | |
| --- | --- |
| **Start here** | [Handbook home](https://github.com/soundphilosopher/pwn-modbus/wiki) |
| Background | [01 · OT/ICS primer](https://github.com/soundphilosopher/pwn-modbus/wiki/01-ot-ics-primer) · [02 · Private & small-vendor sector](https://github.com/soundphilosopher/pwn-modbus/wiki/02-private-sector) |
| This lab | [03 · Architecture](https://github.com/soundphilosopher/pwn-modbus/wiki/03-architecture) · [04 · Attack surface](https://github.com/soundphilosopher/pwn-modbus/wiki/04-attack-surface) · [05 · Threat model](https://github.com/soundphilosopher/pwn-modbus/wiki/05-threat-model) · [06 · The attacks](https://github.com/soundphilosopher/pwn-modbus/wiki/06-attacks) · [07 · Mitigations](https://github.com/soundphilosopher/pwn-modbus/wiki/07-mitigations) |
| Operations | [08 · Commissioning & acceptance](https://github.com/soundphilosopher/pwn-modbus/wiki/08-commissioning) |
| Reference | [Glossary](https://github.com/soundphilosopher/pwn-modbus/wiki/glossary) · [Link gallery](https://github.com/soundphilosopher/pwn-modbus/wiki/links) |

The wiki is a separate git repository — clone it to edit offline:

```bash
git clone https://github.com/soundphilosopher/pwn-modbus.wiki.git
```

## Diagrams

Diagram sources and exports stay in this repo under [`assets/`](assets/), and the wiki
references the exported PNGs by raw URL. The convention:

- The **editable source** is committed as `assets/<name>.excalidraw` (open it at
  [excalidraw.com](https://excalidraw.com) or in the VS Code extension).
- The **rendered image** is committed as a single light-background **PNG**,
  `assets/<name>.png`.

See [`tools/diagrams/`](../tools/diagrams/) for the generator (`gen.py`) and the
no-browser PNG renderer (`pngrender.py`).

---
[Project README](../README.md) · [Handbook wiki](https://github.com/soundphilosopher/pwn-modbus/wiki)
