"""The attacker's catalogue of targets and scenarios — one source of truth.

Both the browser terminal (:mod:`pwn_modbus.attacker.web`) and its tests read the device
list, the per-device attack *paths*, and the friendly blurbs from here, and build the
``pwn-attacker`` command line through :func:`build_argv`. Keeping it in one module means the
terminal's ``list devices`` / ``list commands`` and the narrative ``path`` runs never drift
from what the CLI actually accepts.

Everything here targets this lab's own simulated PLCs. Pointing the tooling at anything you
do not own and have permission to test is illegal.
"""

from __future__ import annotations

CONTAINER_PORT = "502"  # every PLC listens on 502 inside its container

# Each device: the compose service name the attacker addresses, and a one-line blurb.
# Keys are the plain-language names you type (e.g. `run ventilation ...`); the acronym is
# kept in parentheses so you can still map it to the real-world kit.
DEVICES: dict[str, tuple[str, str]] = {
    "solar-inverter": ("plc", "Solar inverter — rooftop PV generation"),
    "heat-pump": ("heatpump", "Heat pump — home heating & hot water"),
    "grid-meter": ("meter", "Grid meter — the energy manager trusts its reading"),
    "ventilation": ("mvhr", "Ventilation unit (MVHR heat-recovery) — indoor air & CO₂"),
    "water-pump": ("vfd", "Water pump (variable-frequency drive / VFD) — household pressure"),
    "backup-power": ("ups", "Backup power supply (UPS) — keeps the home online in an outage"),
    "ev-charger": ("evcharger", "EV charger (EVSE wallbox) — charges the car in the driveway"),
}

# Older / shorter names people may still type, mapped to the readable keys above.
ALIASES: dict[str, str] = {
    "solar": "solar-inverter",
    "inverter": "solar-inverter",
    "heatpump": "heat-pump",
    "meter": "grid-meter",
    "mvhr": "ventilation",
    "vfd": "water-pump",
    "pump": "water-pump",
    "ups": "backup-power",
    "evse": "ev-charger",
    "evcharger": "ev-charger",
    "charger": "ev-charger",
    "ev": "ev-charger",
}

# Fabricated addresses behind the exposed home router, for the terminal's recon theater.
# 198.51.100.0/24 is TEST-NET-2 (RFC 5737) — reserved for documentation, never routable.
EXPOSED_HOST_IP = "198.51.100.7"  # what the fake nmap/Shodan "finds" on the internet
FAKE_IPS: dict[str, str] = {
    "solar-inverter": "192.168.1.21",
    "heat-pump": "192.168.1.22",
    "grid-meter": "192.168.1.23",
    "ventilation": "192.168.1.24",
    "water-pump": "192.168.1.25",
    "backup-power": "192.168.1.26",
    "ev-charger": "192.168.1.27",
}

# Each device's attack path, in order: a read/recon, the attacks, then the restore.
PATHS: dict[str, list[str]] = {
    "solar-inverter": ["recon", "dump", "killswitch", "cap", "overvolt", "restore"],
    "heat-pump": [
        "hp-dump", "freeze", "scald", "legionella",
        "disable-protection", "compressor-abuse", "hp-restore",
    ],
    "grid-meter": ["meter-dump", "meter-spoof", "meter-overbill", "meter-blackout", "meter-restore"],
    "ventilation": ["mvhr-dump", "mvhr-stop", "mvhr-overspeed", "mvhr-frost-off", "mvhr-restore"],
    "water-pump": ["vfd-dump", "vfd-overpressure", "vfd-shortcycle", "vfd-stop", "vfd-restore"],
    "backup-power": ["ups-dump", "ups-kill", "ups-drain", "ups-silence", "ups-restore"],
    "ev-charger": ["evse-dump", "evse-overload", "evse-throttle", "evse-stop", "evse-restore"],
}

# Short, friendly description per scenario (mirrors the pwn-attacker help).
BLURBS: dict[str, str] = {
    "recon": "fingerprint the device over raw Modbus (the Shodan view)",
    "dump": "read ALL telemetry and setpoints — no auth",
    "killswitch": "disconnect the inverter — generation drops to zero",
    "cap": "throttle output via the power limit",
    "overvolt": "corrupt the over-voltage trip — the inverter FAULTs",
    "restore": "reset the inverter to safe defaults",
    "hp-dump": "read all heat-pump telemetry and setpoints",
    "freeze": "heating off in winter — room temperature falls",
    "scald": "raise the hot-water setpoint to a scalding temperature",
    "legionella": "drop the tank cold and disable the Legionella cycle",
    "disable-protection": "frost + Legionella protection off (silent)",
    "compressor-abuse": "remove cycle protection, force continuous max run",
    "hp-restore": "reset the heat pump to safe defaults",
    "meter-dump": "read all meter telemetry and calibration",
    "meter-spoof": "fake export via an offset — fools the HEMS",
    "meter-overbill": "corrupt the CT ratio — metering fraud",
    "meter-blackout": "zero the CT ratio — the meter reports ~0 power",
    "meter-restore": "reset the meter calibration",
    "mvhr-dump": "read all ventilation-unit telemetry and controls",
    "mvhr-stop": "switch the ventilation off — indoor CO₂ climbs",
    "mvhr-overspeed": "peg the ventilation fans past their rating",
    "mvhr-frost-off": "disable the heat-exchanger's frost protection",
    "mvhr-restore": "reset the ventilation unit to safe defaults",
    "vfd-dump": "read all water-pump drive telemetry and controls",
    "vfd-overpressure": "force max frequency — dead-head the water pump",
    "vfd-shortcycle": "zero the minimum run time — short-cycle the pump motor",
    "vfd-stop": "stop the water pump — cut the water supply",
    "vfd-restore": "reset the water-pump drive to safe defaults",
    "ups-dump": "read all backup-power (UPS) telemetry and controls",
    "ups-kill": "open the output relay — cut the protected load now",
    "ups-drain": "charger off + self-test — empty the backup battery",
    "ups-silence": "mute the audible alarm (stealth)",
    "ups-restore": "reset the backup-power supply to safe defaults",
    "evse-dump": "read all EV-charger telemetry and controls",
    "evse-overload": "defeat load management — overload the supply, trip the breaker",
    "evse-throttle": "pin the current limit to 6 A — the car charges at a trickle",
    "evse-stop": "clear the charge enable — the car never charges",
    "evse-restore": "reset the EV charger to safe defaults",
}

# scenario -> device, derived from PATHS so there is a single source of truth.
SCENARIO_DEVICE: dict[str, str] = {
    scenario: device for device, scenarios in PATHS.items() for scenario in scenarios
}


def resolve_device(name: str) -> str | None:
    """Map a typed device name or alias to a canonical device key, or None."""
    key = ALIASES.get(name, name)
    return key if key in DEVICES else None


def build_argv(scenario: str, extra: list[str], *, mode: str) -> list[str]:
    """The ``pwn-attacker`` argv for one scenario.

    ``docker`` mode addresses the PLC by its compose service name on port 502 (the attacker
    container reaches it over ``exposed_net``). ``local`` mode lets the CLI auto-select the
    right localhost port per scenario, exactly as it does on the command line.
    """
    if mode == "docker":
        device = SCENARIO_DEVICE[scenario]
        host = DEVICES[device][0]
        return [
            "pwn-attacker", "--host", host, "--port", CONTAINER_PORT, scenario, *extra,
        ]
    return ["pwn-attacker", scenario, *extra]
