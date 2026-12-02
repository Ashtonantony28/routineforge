"""Write the shared validator fixtures (tests/fixtures/).

Both validators (Python ``routineforge.validate`` and Kotlin ``io.routineforge.engine.Validator``)
must report exactly ``expected.json``'s codes for every file: the golden-model check (ADR 0004).
Regenerating is a reviewed change.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures"

BASE = {
    "schema": "routineforge/v1", "id": "base", "name": "Base", "description": "Fixture base.",
    "enabled": True, "tags": ["test"],
    "triggers": [{"type": "manual", "label": "Run"}],
    "conditions": [],
    "actions": [{"type": "notify", "title": "Hi", "text": "Battery {battery}%"}],
}


def mk(**over):
    a = copy.deepcopy(BASE)
    a.update(over)
    return a


T_NIGHT = {"type": "time", "at": "23:00", "days": ["mon", "tue"]}
CASES: dict[str, tuple[object, list[str]]] = {
    # valid ------------------------------------------------------------------------------------
    "valid/minimal.json": (mk(), []),
    "valid/window-wraps-midnight.json": (mk(triggers=[T_NIGHT], conditions=[{"type": "time_window", "start": "22:00", "end": "02:00"}]), []),
    "valid/variables.json": (mk(actions=[{"type": "set_variable", "name": "who", "value": "{device_name}"},
                                         {"type": "notify", "title": "Hi {who}", "text": "{time}"}]), []),
    "valid/warn-ui-from-background.json": (mk(triggers=[{"type": "charger", "state": "connected"}],
                                              actions=[{"type": "open_app", "package": "com.spotify.music"}]), ["W020"]),
    "valid/warn-unknown-placeholder.json": (mk(actions=[{"type": "notify", "title": "x", "text": "{mystery}"}]), ["W016"]),
    "valid/warn-get-body.json": (mk(actions=[{"type": "webhook", "method": "GET", "url": "https://example.com/x", "body": "y"}]), ["W025"]),
    "valid/bundle-two.json": ({"schema": "routineforge/bundle-v1", "name": "Two", "automations": [
        mk(id="one", actions=[{"type": "set_variable", "name": "flag", "value": "1"}]),
        mk(id="two", actions=[{"type": "run_automation", "id": "one"}, {"type": "log", "message": "{flag}"}]),
    ]}, []),
    "valid/bundle-missing-target.json": ({"schema": "routineforge/bundle-v1", "name": "Missing", "automations": [
        mk(id="one", actions=[{"type": "run_automation", "id": "ghost"}])]}, ["W012"]),
    # schema errors ----------------------------------------------------------------------------
    "invalid/wrong-schema-id.json": (mk(schema="routineforge/v0"), ["E001"]),
    "invalid/unknown-action.json": (mk(actions=[{"type": "toggle_wifi", "state": "on"}]), ["E001"]),
    "invalid/missing-field.json": (mk(actions=[{"type": "notify", "title": "x"}]), ["E001"]),
    "invalid/extra-field.json": (mk(actions=[{"type": "vibrate", "pattern": "short", "times": 3}]), ["E001"]),
    "invalid/bad-time.json": (mk(triggers=[{"type": "time", "at": "7:30", "days": ["mon"]}]), ["E001"]),
    "invalid/interval-too-short.json": (mk(triggers=[{"type": "interval", "minutes": 5}]), ["E001"]),
    "invalid/volume-out-of-range.json": (mk(actions=[{"type": "volume", "stream": "media", "percent": 150}]), ["E001"]),
    "invalid/http-webhook.json": (mk(actions=[{"type": "webhook", "method": "POST", "url": "http://example.com", "body": ""}]), ["E001"]),
    "invalid/no-triggers.json": (mk(triggers=[]), ["E001"]),
    "invalid/bad-id.json": (mk(id="Bad ID"), ["E001"]),
    # lint errors ------------------------------------------------------------------------------
    "invalid/empty-window.json": (mk(conditions=[{"type": "time_window", "start": "09:00", "end": "09:00"}]), ["E011"]),
    "invalid/self-call.json": (mk(actions=[{"type": "run_automation", "id": "base"}]), ["E012"]),
    "invalid/too-much-waiting.json": (mk(actions=[{"type": "wait", "seconds": 400}, {"type": "wait", "seconds": 300}]), ["E013"]),
    "invalid/open-app-empty.json": (mk(actions=[{"type": "open_app", "package": ""}]), ["E014"]),
    "invalid/listen-to-self.json": (mk(triggers=[{"type": "notification", "package": "io.routineforge", "text_contains": ""}]), ["E015"]),
    "invalid/charger-contradiction.json": (mk(triggers=[{"type": "charger", "state": "connected"}],
                                              conditions=[{"type": "charging", "is": False}]), ["E021"]),
    "invalid/days-never-overlap.json": (mk(triggers=[T_NIGHT], conditions=[{"type": "day_of_week", "days": ["sat", "sun"]}]), ["E022"]),
    "invalid/time-outside-window.json": (mk(triggers=[T_NIGHT], conditions=[{"type": "time_window", "start": "08:00", "end": "17:00"}]), ["E023"]),
    "invalid/shadow-builtin.json": (mk(actions=[{"type": "set_variable", "name": "battery", "value": "1"}]), ["E026"]),
    "invalid/bundle-duplicate-id.json": ({"schema": "routineforge/bundle-v1", "name": "Dup", "automations": [mk(), mk()]}, ["E010"]),
}


def main() -> None:
    expected = {}
    for rel, (doc, codes) in CASES.items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        expected[rel] = sorted(set(codes))
    (ROOT / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    # Cross-language codec check: Kotlin's Pack.decode must read what Python's pack.encode wrote.
    import sys
    sys.path.insert(0, str(ROOT.parents[1] / "python"))
    from routineforge import pack
    sample = CASES["valid/variables.json"][0]
    golden = {"payload": pack.encode(sample), "json": pack.minify(sample)}
    (ROOT / "pack-golden.json").write_text(json.dumps(golden, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(CASES)} fixtures")


if __name__ == "__main__":
    main()
