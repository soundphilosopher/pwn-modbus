"""Tests for the attacker catalogue — it must stay in step with the CLI it drives."""

from __future__ import annotations

from pwn_modbus.attacker import catalog
from pwn_modbus.attacker.__main__ import (
    _EVSE_SCENARIOS,
    _HP_SCENARIOS,
    _METER_SCENARIOS,
    _MVHR_SCENARIOS,
    _UPS_SCENARIOS,
    _VFD_SCENARIOS,
)

# The solar scenarios have no dedicated set in the CLI; list them here for the coverage check.
_SOLAR_SCENARIOS = {"recon", "dump", "killswitch", "cap", "overvolt", "restore"}
_ALL_CLI_SCENARIOS = (
    _SOLAR_SCENARIOS
    | _HP_SCENARIOS
    | _METER_SCENARIOS
    | _MVHR_SCENARIOS
    | _VFD_SCENARIOS
    | _UPS_SCENARIOS
    | _EVSE_SCENARIOS
)


def test_every_path_scenario_is_a_real_cli_scenario():
    for device, scenarios in catalog.PATHS.items():
        for scenario in scenarios:
            assert scenario in _ALL_CLI_SCENARIOS, f"{device}: {scenario} not in the CLI"


def test_scenario_device_covers_every_path_step():
    expected = {s for steps in catalog.PATHS.values() for s in steps}
    assert set(catalog.SCENARIO_DEVICE) == expected


def test_every_scenario_has_a_blurb():
    for scenario in catalog.SCENARIO_DEVICE:
        assert catalog.BLURBS.get(scenario), scenario


def test_devices_have_fake_ips():
    assert set(catalog.FAKE_IPS) == set(catalog.DEVICES)


def test_aliases_point_at_real_devices():
    for alias, target in catalog.ALIASES.items():
        assert target in catalog.DEVICES, alias


def test_resolve_device_handles_names_and_aliases():
    assert catalog.resolve_device("ev-charger") == "ev-charger"
    assert catalog.resolve_device("evse") == "ev-charger"
    assert catalog.resolve_device("nope") is None


def test_build_argv_docker_addresses_the_service():
    argv = catalog.build_argv("evse-overload", [], mode="docker")
    assert argv == ["pwn-attacker", "--host", "evcharger", "--port", "502", "evse-overload"]


def test_build_argv_local_lets_the_cli_pick_the_port():
    argv = catalog.build_argv("freeze", [], mode="local")
    assert argv == ["pwn-attacker", "freeze"]


def test_build_argv_passes_extra_args_through():
    argv = catalog.build_argv("evse-throttle", ["--amps", "10"], mode="docker")
    assert argv[-3:] == ["evse-throttle", "--amps", "10"]
