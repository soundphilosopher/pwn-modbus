# Security & Scope

## What this project is

`pwn-modbus` is an **educational lab**. It demonstrates, against its own simulated
devices, why Modbus/TCP must never be exposed to an untrusted network. Modbus has
**no authentication, no authorization, and no encryption**; this repository exists to
make that risk visible and to teach the mitigations that address it.

## Scope & ethics

- **Everything here is simulated.** The "PLCs" are local Modbus/TCP servers driven by
  physics/thermal/charge models. The HMI, gateway, energy manager and attacker all run
  on your own machine or a local Docker network.
- **The included attacker tools target only this lab's own simulated components.** They
  ship configured for `127.0.0.1` (local run) or the lab's internal Docker service
  names (containers). The only network addresses in the offensive code are
  [RFC 5737](https://datatracker.ietf.org/doc/html/rfc5737) documentation ranges
  (e.g. `198.51.100.0/24`, TEST-NET, never routable), used purely for on-screen effect.
- **This software contains no functionality to discover, scan, enumerate, or target
  real devices.** There is no port scanner, no internet sweep, and no real-device
  address anywhere in the code. The `nmap`/Shodan output shown in the browser attacker
  console is scripted theatre, not a working scanner.
- **Using any of these techniques against a device you do not own and do not have
  explicit, written permission to test is illegal.** In Germany this can fall under
  §§ 202a, 202b, 303a, 303b StGB, among others. Don't.

## Responsible disclosure (of real exposed devices)

If you discover a genuinely exposed Modbus device in the wild, do **not** connect to it,
log in, or send it any request. Rely on passively available data only, and report it
through the proper channel:

- the operator or vendor, via their published security/abuse contact, or
- a national CERT — in Germany, **CERT-Bund** (`certbund@bsi.bund.de`), and the
  network's abuse contact from WHOIS.

## Reporting a problem in *this* repository

If you find a bug or a safety issue in the lab itself (for example, a default that could
cause the simulation to behave unsafely, or anything that makes the project easier to
misuse against real systems), please open a GitHub issue, or contact the maintainer
privately if you believe public disclosure would be harmful.

Supported version: the latest commit on the default branch.
