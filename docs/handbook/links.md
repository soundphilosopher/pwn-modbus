# Link gallery

A curated, categorized set of external resources. Kept short on purpose — a few good links
per topic beat a dump. Dual-use tools are listed for **defensive research and learning**;
use them only against systems you own or are authorized to test.

> Links curated December 2026; external pages move — if one 404s, search the title.

## Standards & frameworks

- [IEC 62443 series (ISA)](https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series-of-standards) — zones & conduits, security levels.
- [NIST SP 800-82 — Guide to OT Security](https://csrc.nist.gov/pubs/sp/800/82/r3/final) — the canonical OT security guide.
- [MITRE ATT&CK for ICS](https://attack.mitre.org/matrices/ics/) — adversary tactics & techniques for control systems.
- [ISA-95 / Purdue model (ISA)](https://www.isa.org/standards-and-publications/isa-standards/isa-standards-committees/isa95) — the layered reference architecture.
- [NERC CIP](https://www.nerc.com/pa/Stand/Pages/CIPStandards.aspx) — bulk-power-system cyber standards.

## Government & CERT

- [CISA — Industrial Control Systems](https://www.cisa.gov/topics/industrial-control-systems) — advisories, guidance, alerts.
- [CISA ICS advisories](https://www.cisa.gov/news-events/cybersecurity-advisories) — vendor/device vulnerability notices.
- [UK NCSC](https://www.ncsc.gov.uk/) — guidance incl. OT/SCADA.
- [ENISA](https://www.enisa.europa.eu/) — EU agency; ICS/SCADA and smart-grid reports.

## Protocols & specifications

- [Modbus specifications (modbus.org)](https://modbus.org/specs.php) — the protocol spec and TCP guide.
- [Modbus/TCP Security spec](https://modbus.org/docs/MB-TCP-Security-v21_2018-07-24.pdf) — TLS + client-cert extension.
- [SunSpec Alliance](https://sunspec.org/) — the DER/inverter Modbus information models.
- [SG Ready explained (gridX)](https://www.gridx.ai/knowledge/sg-ready) — the heat-pump demand-response states.
- [OPC UA (OPC Foundation)](https://opcfoundation.org/about/opc-technologies/opc-ua/) — the authenticated modern alternative.
- [BACnet](http://www.bacnet.org/) — building-automation protocol.

## Tooling (defensive / research)

- [pymodbus](https://pymodbus.readthedocs.io/) — the Python Modbus stack this lab is built on.
- [Wireshark](https://www.wireshark.org/) — packet analysis; has a Modbus dissector.
- [Nmap](https://nmap.org/nsedoc/scripts/modbus-discover.html) — `modbus-discover` NSE script.
- [Shodan](https://www.shodan.io/) — search engine for internet-exposed devices (check *your own* perimeter).
- [Censys](https://search.censys.io/) — internet-wide scanning/search.
- [OpenPLC](https://openplcproject.com/) — an open-source soft PLC for building labs.
- [Conpot](https://github.com/mushorg/conpot) — an ICS/SCADA honeypot.
- [Node-RED](https://nodered.org/) — flow-based wiring used in a lot of home automation.

## Learning, labs & CTFs

- [SANS ICS Security](https://www.sans.org/industrial-control-systems-security/) — courses, posters, whitepapers.
- [GRFICS](https://github.com/Fortiphyd/GRFICSv2) — a graphical realistic ICS simulation for security training.
- [Dale Peterson / S4](https://dale-peterson.com/) — long-running OT-security commentary and conference.
- [CISA ICS training](https://www.cisa.gov/ics-training-available-through-cisa) — free ICS cybersecurity training.

## Incidents & case studies (why this matters)

- [Stuxnet (Wikipedia)](https://en.wikipedia.org/wiki/Stuxnet) — PLC manipulation at Natanz.
- [Industroyer / CRASHOVERRIDE (Wikipedia)](https://en.wikipedia.org/wiki/Industroyer) — grid-targeting malware.
- [TRITON / TRISIS (Wikipedia)](https://en.wikipedia.org/wiki/Triton_(malware)) — malware targeting a safety system (SIS).
- [Oldsmar water-treatment intrusion (Wikipedia)](https://en.wikipedia.org/wiki/Oldsmar_water_treatment_plant_hack) — remote tampering with a small utility.

## Reading

- *Guide to Operational Technology Security* — NIST SP 800-82 (above).
- Books: *Hacking Exposed: Industrial Control Systems*; *Practical IoT Hacking*;
  Langner, *Robust Control System Networks*.

---
[← Handbook index](../README.md) · [Glossary](glossary.md)
