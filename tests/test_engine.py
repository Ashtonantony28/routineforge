"""ADR 0007: the reference engine reproduces the committed scenario traces (Kotlin checks the same)."""

import json

import pytest

from routineforge.engine import Engine, State, resolve, run_resolved
from routineforge.validate import validate

from .conftest import ROOT

SC = sorted((ROOT / "tests/fixtures/scenarios").glob("*.json"))
LIB = {p.stem: json.loads(p.read_text()) for p in (ROOT / "library").glob("*.json")}


def _autos(fx):
    return [LIB[i] for i in fx["library"]] + fx["automations"]


@pytest.mark.parametrize("path", SC, ids=lambda p: p.stem)
def test_trace_is_stable(path):
    fx = json.loads(path.read_text())
    for a in fx["automations"]:
        assert validate(a).ok
    trace, _ = run_resolved(_autos(fx), fx["state"], fx["start"], fx["steps"])
    assert trace == fx["trace"]


def test_resolve_orders_timed_events_before_user_events():
    a = LIB["assignment-check"]
    steps = resolve([a], {"start": "2026-12-07T16:00", "steps": [{"at": "17:00", "event": {"type": "boot"}}]})
    assert [s["event"]["type"] for s in steps] == ["time_fired", "boot"]


def test_battery_fires_on_crossing_only():
    e = Engine([LIB["battery-low-20"]], State(now=__import__("datetime").datetime(2026, 12, 7, 12)))
    assert e.dispatch({"type": "battery", "percent": 25}) == []
    assert e.dispatch({"type": "battery", "percent": 19})[0].ran
    assert e.dispatch({"type": "battery", "percent": 18}) == []


def test_simulator_exposes_silent_skip():
    """leave-the-house calls leave-home, whose 06:00-12:00 window makes it a no-op in the evening."""
    fx = json.loads((ROOT / "tests/fixtures/scenarios/school-day.json").read_text())
    line = next(l for l in fx["trace"] if "-> leave-the-house" in l)
    assert "leave-home>" not in line


def test_depth_cap_logs():
    fx = json.loads((ROOT / "tests/fixtures/scenarios/chains-and-variables.json").read_text())
    _, log = run_resolved(_autos(fx), fx["state"], fx["start"], fx["steps"])
    assert any("nested deeper" in l for l in log)


def test_cli_simulate(capsys):
    from routineforge.cli import main

    assert main(["simulate", str(ROOT / "examples/school-day.json")]) == 0
    assert "morning-unplug ran" in capsys.readouterr().out
