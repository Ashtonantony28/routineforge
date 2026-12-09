"""Write day-simulation fixtures (tests/fixtures/scenarios/) from the Python reference engine.

Each fixture holds the automations, the resolved step list and the expected trace. The Kotlin
engine must reproduce the trace exactly (ADR 0007). Regenerating is a reviewed change.

    python tools/build_scenarios.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from routineforge.engine import resolve, run_resolved  # noqa: E402

LIB = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "library").glob("*.json"))}
OUT = ROOT / "tests" / "fixtures" / "scenarios"


def ev(type_, **kw):
    return {"type": type_, **kw}


SCENARIOS = {
    "school-day": {
        "description": "A Monday on campus with the whole starter library installed.",
        "automations": sorted(LIB),
        "start": "2026-12-07T06:30",
        "state": {"battery": 88, "charging": True, "ringer": "normal", "ssid": "HOME-WIFI"},
        "steps": [
            {"at": "07:10", "set": {"charging": False}, "event": ev("charger", connected=False)},
            {"at": "07:25", "event": ev("headset", connected=True)},
            {"at": "07:40", "set": {"ssid": None}, "event": ev("wifi", ssid="HOME-WIFI", connected=False)},
            {"at": "08:05", "event": ev("bluetooth", name="Car", connected=True)},
            {"at": "08:30", "event": ev("bluetooth", name="Car", connected=False)},
            {"at": "08:35", "event": ev("headset", connected=False)},
            {"at": "08:40", "set": {"ssid": "eduroam"}, "event": ev("wifi", ssid="eduroam", connected=True)},
            {"at": "08:55", "event": ev("tile", slot=1)},
            {"at": "10:10", "event": ev("notification", package="com.d2l.brightspace.student.android", title="CMPE 223", text="Lab 4 posted")},
            {"at": "11:50", "event": ev("tile", slot=2)},
            {"at": "12:15", "event": ev("notification", package="com.whatsapp", title="Mom", text="URGENT call me when you can")},
            {"at": "13:00", "set": {"battery": 21}, "event": ev("battery", percent=21)},
            {"at": "13:20", "set": {"battery": 19}, "event": ev("battery", percent=19)},
            {"at": "14:05", "event": ev("notification", package="com.google.android.gm", title="Interview invite: Shopify", text="Please pick a time")},
            {"at": "16:30", "set": {"ssid": None}, "event": ev("wifi", ssid="eduroam", connected=False)},
            {"at": "17:10", "set": {"ssid": "HOME-WIFI"}, "event": ev("wifi", ssid="HOME-WIFI", connected=True)},
            {"at": "18:00", "event": ev("manual", automation_id="leave-the-house")},
            {"at": "23:20", "set": {"charging": True}, "event": ev("charger", connected=True)},
            {"at": "d1 00:40", "event": ev("screen", on=True)},
        ],
    },
    "saturday": {
        "description": "A weekend: no school triggers, gym tile, late charge.",
        "automations": sorted(LIB),
        "start": "2026-12-12T09:00",
        "state": {"battery": 55, "charging": False, "ssid": "HOME-WIFI"},
        "steps": [
            {"at": "10:00", "event": ev("tile", slot=3)},
            {"at": "11:30", "event": ev("headset", connected=True)},
            {"at": "11:31", "event": ev("manual", automation_id="skip-track")},
            {"at": "15:00", "event": ev("notification", package="com.amazon.mShop.android.shopping", title="Delivered", text="Your package was delivered")},
            {"at": "20:00", "set": {"battery": 9}, "event": ev("battery", percent=9)},
            {"at": "20:01", "set": {"battery": 8}, "event": ev("battery", percent=8)},
            {"at": "22:45", "set": {"charging": True}, "event": ev("charger", connected=True)},
            {"at": "23:59", "event": ev("boot")},
        ],
    },
}

INLINE = {
    "chains-and-variables": {
        "description": "Variables across automations, run_automation nesting and the depth cap.",
        "automations": [
            {"schema": "routineforge/v1", "id": "outer", "name": "Outer", "description": "d", "enabled": True, "tags": [],
             "triggers": [{"type": "manual", "label": "Outer"}], "conditions": [],
             "actions": [{"type": "set_variable", "name": "who", "value": "{device_name} at {time}"},
                         {"type": "run_automation", "id": "inner"}, {"type": "log", "message": "done {who}"}]},
            {"schema": "routineforge/v1", "id": "inner", "name": "Inner", "description": "d", "enabled": True, "tags": [],
             "triggers": [{"type": "manual", "label": "Inner"}], "conditions": [{"type": "battery", "op": "above", "percent": 10}],
             "actions": [{"type": "notify", "title": "Hi {who}", "text": "{battery}% {charging} {day}"}]},
            {"schema": "routineforge/v1", "id": "ping", "name": "Ping", "description": "d", "enabled": True, "tags": [],
             "triggers": [{"type": "manual", "label": "Ping"}], "conditions": [], "actions": [{"type": "run_automation", "id": "pong"}]},
            {"schema": "routineforge/v1", "id": "pong", "name": "Pong", "description": "d", "enabled": True, "tags": [],
             "triggers": [{"type": "manual", "label": "Pong"}], "conditions": [], "actions": [{"type": "run_automation", "id": "ping"}]},
        ],
        "start": "2026-12-09T12:00",
        "state": {"battery": 50},
        "steps": [
            {"at": "12:01", "event": ev("manual", automation_id="outer")},
            {"at": "12:02", "set": {"battery": 5}, "event": ev("manual", automation_id="outer")},
            {"at": "12:03", "event": ev("manual", automation_id="ping")},
        ],
    },
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, sc in {**SCENARIOS, **INLINE}.items():
        autos = [LIB[i] if isinstance(i, str) else i for i in sc["automations"]]
        steps = resolve(autos, sc)
        trace, log = run_resolved(autos, sc["state"], sc["start"], steps)
        fixture = {"description": sc["description"], "start": sc["start"], "state": sc["state"],
                   "library": [i for i in sc["automations"] if isinstance(i, str)],
                   "automations": [i for i in sc["automations"] if not isinstance(i, str)],
                   "steps": steps, "trace": trace}
        (OUT / f"{name}.json").write_text(json.dumps(fixture, indent=1) + "\n", encoding="utf-8")
        print(f"{name}: {len(steps)} steps, {len(trace)} trace lines")


if __name__ == "__main__":
    main()
