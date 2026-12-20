#!/usr/bin/env python3
"""Drive the pwn-modbus attacker along whole attack paths — one friendly command.

The attacker CLI (``pwn-attacker``) already auto-picks the right port per scenario
locally, so the ``uv`` way is terse. The Docker way is not: every attack means typing

    docker compose -f docker-compose.yml -f docker-compose.exposed.yml \\
        run --rm attacker pwn-attacker --host heatpump --port 502 freeze

and remembering which ``--host``/``--port`` each scenario wants. This script removes
all of that. It knows which device every scenario targets, bundles them into narrative
*attack paths* (recon -> dump -> attack -> pause so you watch the HMI -> restore), and
runs them against either the local ``uv`` lab or the Docker lab.

Examples (watch http://localhost:8000 the whole time):

    # Run a whole device's attack path against the Docker lab (the default mode).
    python tools/attack.py path heat-pump
    python tools/attack.py path grid-meter

    # Every device, back to back.
    python tools/attack.py path all

    # A single scenario, device resolved for you (extra flags pass straight through).
    python tools/attack.py run freeze
    python tools/attack.py run scald --temp 72
    python tools/attack.py run cap --pct 10

    # Same, but against the local `uv run` lab instead of Docker.
    python tools/attack.py --local path water-pump

    # Wait for Enter between steps instead of a timed pause; see commands only.
    python tools/attack.py --step path solar-inverter
    python tools/attack.py --dry-run path all

    # List everything this script can do.
    python tools/attack.py list

For Docker the lab must be up with the *exposed* overlay (that is the whole point —
segmentation is what stops the attack otherwise):

    docker compose -f docker-compose.yml -f docker-compose.exposed.yml up --build

This script only targets this lab's own simulated PLCs. Pointing it at anything you do
not own and have permission to test is illegal.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time

# --- Compose wiring (must match docker-compose.yml) -------------------------------
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.exposed.yml")
ATTACKER_SERVICE = "attacker"
CONTAINER_PORT = "502"  # every PLC listens on 502 inside its container

# Each device: the compose service name the attacker addresses, and a one-line blurb.
# Keys are the plain-language names you type (e.g. `path ventilation`); the acronym is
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


# --- Pretty output ----------------------------------------------------------------
_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def _bold(t: str) -> str:
    return _c("1", t)


def _dim(t: str) -> str:
    return _c("2", t)


def _red(t: str) -> str:
    return _c("1;31", t)


def _green(t: str) -> str:
    return _c("32", t)


def _cyan(t: str) -> str:
    return _c("36", t)


def _kind(scenario: str) -> str:
    """Classify a scenario so we know how to frame it and whether to pause after it."""
    if scenario == "recon" or scenario.endswith("dump"):
        return "read"
    if scenario.endswith("restore"):
        return "restore"
    return "attack"


# --- Command building -------------------------------------------------------------
def build_command(scenario: str, extra: list[str], docker: bool) -> list[str]:
    """The argv for one scenario, for either the Docker or the local lab."""
    if not docker:
        # Local: the attacker auto-selects the right port per scenario.
        return ["uv", "run", "pwn-attacker", scenario, *extra]

    device = SCENARIO_DEVICE[scenario]
    host = DEVICES[device][0]
    files: list[str] = []
    for f in COMPOSE_FILES:
        files += ["-f", f]
    # `exec` reuses the already-running idle attacker container — fast, no per-step
    # container churn. -T keeps it non-interactive so output pipes cleanly.
    return [
        "docker", "compose", *files, "exec", "-T", ATTACKER_SERVICE,
        "pwn-attacker", "--host", host, "--port", CONTAINER_PORT, scenario, *extra,
    ]


def run_step(scenario: str, extra: list[str], docker: bool, dry_run: bool) -> int:
    cmd = build_command(scenario, extra, docker)
    kind = _kind(scenario)
    tag = {"attack": _red("ATTACK"), "read": _cyan("READ"), "restore": _green("RESTORE")}[kind]
    blurb = BLURBS.get(scenario, "")

    print()
    print(f"  {tag}  {_bold(scenario)}  {_dim('— ' + blurb) if blurb else ''}")
    print(f"  {_dim('$ ' + ' '.join(cmd))}")
    if dry_run:
        return 0
    sys.stdout.flush()  # keep our banner ahead of the child's output when piped
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        print(_red(f"  ! step '{scenario}' exited {result.returncode}"))
    return result.returncode


def pause(scenario: str, step_mode: bool, seconds: float, dry_run: bool) -> None:
    if dry_run or _kind(scenario) != "attack" or (seconds <= 0 and not step_mode):
        return
    if step_mode:
        try:
            input(_dim("  … watch the HMI, then press Enter to continue "))
        except (EOFError, KeyboardInterrupt):
            print()
    else:
        print(_dim(f"  … watching the HMI for {seconds:g}s "))
        time.sleep(seconds)


# --- Pre-flight -------------------------------------------------------------------
def preflight(docker: bool) -> str | None:
    """Return an error message if the chosen mode can't run, else None."""
    tool = "docker" if docker else "uv"
    if shutil.which(tool) is None:
        return f"'{tool}' is not on PATH — install it or switch modes."
    if docker:
        files: list[str] = []
        for f in COMPOSE_FILES:
            files += ["-f", f]
        probe = subprocess.run(
            ["docker", "compose", *files, "ps", "--status=running", "--services"],
            check=False, capture_output=True, text=True,
        )
        if ATTACKER_SERVICE not in probe.stdout.split():
            return (
                "the Docker lab isn't running. Bring it up with the exposed overlay first:\n"
                "    docker compose -f docker-compose.yml -f docker-compose.exposed.yml up --build\n"
                "  (or run against the local lab instead with --local)"
            )
    return None


# --- Path / run drivers -----------------------------------------------------------
def run_path(
    devices: list[str], *, docker: bool, step_mode: bool, seconds: float,
    dry_run: bool, no_restore: bool,
) -> int:
    rc = 0
    for device in devices:
        host_label = DEVICES[device][1]
        print()
        print(_bold(f"━━ attack path: {device} ") + _dim(f"— {host_label}"))
        for scenario in PATHS[device]:
            if no_restore and _kind(scenario) == "restore":
                print(_dim(f"\n  (skipping {scenario} — --no-restore)"))
                continue
            rc |= run_step(scenario, [], docker, dry_run)
            pause(scenario, step_mode, seconds, dry_run)
    print()
    if not dry_run:
        where = "the Docker lab" if docker else "the local lab"
        print(_green(f"Done — ran {', '.join(devices)} against {where}."))
        if no_restore:
            print(_dim("Devices left in their attacked state (--no-restore). "
                       "Re-run without it, or use `run <device>-restore`, to recover."))
    return rc


def cmd_list() -> None:
    print(_bold("Attack paths") + _dim("  (python tools/attack.py path <name>)"))
    for device, scenarios in PATHS.items():
        print(f"  {_bold(device):<22} {_dim(DEVICES[device][1])}")
        attacks = [s for s in scenarios if _kind(s) == "attack"]
        print(f"      {_dim('attacks: ' + ', '.join(attacks))}")
    print(f"  {_bold('all'):<22} {_dim('every path above, in order')}")
    print()
    print(_bold("Single scenarios") + _dim("  (python tools/attack.py run <scenario> [args])"))
    for scenario in SCENARIO_DEVICE:
        print(f"  {scenario:<20} {_dim(BLURBS.get(scenario, ''))}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="attack.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--docker", action="store_true", help="target the Docker lab (default)")
    mode.add_argument("--local", action="store_true", help="target the local `uv run` lab")
    pacing = parser.add_mutually_exclusive_group()
    pacing.add_argument(
        "--pause", type=float, default=6.0, metavar="S",
        help="seconds to wait after each attack so you can watch the HMI (default: 6)",
    )
    pacing.add_argument(
        "--step", action="store_true",
        help="wait for Enter after each attack instead of a timed pause",
    )
    parser.add_argument(
        "--no-restore", action="store_true",
        help="leave devices in their attacked state (skip the restore steps)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print the commands without running them",
    )

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list every attack path and scenario")
    p_path = sub.add_parser("path", help="run one or more whole device attack paths")
    p_path.add_argument(
        "targets", nargs="+", metavar="DEVICE",
        help=f"one or more of: {', '.join(PATHS)}, all "
             "(short names like mvhr, vfd, ups also work)",
    )
    p_run = sub.add_parser("run", help="run a single scenario (device resolved for you)")
    p_run.add_argument("scenario", metavar="SCENARIO", help="e.g. freeze, meter-spoof, ups-kill")
    p_run.add_argument(
        "extra", nargs=argparse.REMAINDER,
        help="extra flags passed straight to pwn-attacker, e.g. --pct 10",
    )

    args = parser.parse_args(argv)
    docker = not args.local  # Docker is the default; --local opts out.

    if args.command == "list":
        cmd_list()
        return 0

    if args.command == "path":
        targets: list[str] = []
        for raw in args.targets:
            t = ALIASES.get(raw, raw)  # accept the old short names too
            if t == "all":
                targets += list(PATHS)
            elif t in PATHS:
                targets.append(t)
            else:
                parser.error(f"unknown device '{raw}' (choose from: {', '.join(PATHS)}, all)")
        # De-duplicate while keeping order.
        seen: set[str] = set()
        targets = [t for t in targets if not (t in seen or seen.add(t))]
    else:  # run
        if args.scenario not in SCENARIO_DEVICE:
            parser.error(f"unknown scenario '{args.scenario}'. Try: python tools/attack.py list")

    if not args.dry_run:
        err = preflight(docker)
        if err:
            print(_red("Cannot start: ") + err, file=sys.stderr)
            return 2

    if args.command == "path":
        return run_path(
            targets, docker=docker, step_mode=args.step, seconds=args.pause,
            dry_run=args.dry_run, no_restore=args.no_restore,
        )
    # run
    extra = [a for a in args.extra if a != "--"]
    return run_step(args.scenario, extra, docker, args.dry_run)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        sys.exit(130)
