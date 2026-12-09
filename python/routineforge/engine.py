"""Python reference engine and day simulator (ADR 0007).

Mirrors ``android/engine/.../Engine.kt`` rule for rule: trigger matching (including battery
threshold *crossing*), conditions, placeholder expansion, ``run_automation`` depth cap. The phone
runs the Kotlin engine; this one exists so a whole day of events can be replayed on a laptop
(``rf simulate``) and so both engines can be checked against the same scenario traces.

A scenario is JSON::

    {"start": "2026-12-02T07:00", "state": {"battery": 80, "charging": false, "ringer": "normal",
     "ssid": null, "device_name": "Galaxy S26"},
     "steps": [{"at": "07:30", "set": {"charging": false}, "event": {"type": "charger", "connected": false}}, ...]}

Events: time/interval fire for every enabled automation's matching trigger at that minute
(computed, not listed), plus the explicit ``event`` of each step.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from . import catalogue as cat
from .validate import OWN_PACKAGE, in_window

PLACEHOLDER_RE = re.compile(r"\{([a-z0-9_]+)\}")
MAX_DEPTH = 4
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass
class State:
    now: datetime
    battery: int = 80
    charging: bool = False
    ringer: str = "normal"
    ssid: str | None = None
    device_name: str = "Galaxy S26"


@dataclass
class Record:
    automation_id: str
    ran: bool
    reason: str
    actions: list[str] = field(default_factory=list)


def fmt_value(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "|".join(fmt_value(x) for x in v)
    return str(v)


def fmt_action(a: dict[str, Any]) -> str:
    """Canonical one-line form shared with the Kotlin trace: ``type(k=v,k=v)`` in field order."""
    return a["type"] + "(" + ",".join(f"{k}={fmt_value(v)}" for k, v in a.items() if k != "type") + ")"


def fmt_event(e: dict[str, Any]) -> str:
    return e["type"] + "(" + ",".join(f"{k}={fmt_value(v)}" for k, v in e.items() if k != "type") + ")"


class Engine:
    def __init__(self, automations: list[dict[str, Any]], state: State) -> None:
        self.automations = automations
        self.state = state
        self.variables: dict[str, str] = {}
        self.last_battery: int | None = None
        self.log: list[str] = []

    # --- matching -------------------------------------------------------------------------------
    def matches(self, a: dict, index: int, t: dict, e: dict, prev_battery: int | None) -> bool:
        et, tt = e["type"], t["type"]
        if tt in ("time", "interval"):
            return et == f"{tt}_fired" and e["automation_id"] == a["id"] and e["trigger_index"] == index
        if tt == "charger":
            return et == "charger" and e["connected"] == (t["state"] == "connected")
        if tt == "battery_level":
            if et != "battery" or prev_battery is None:
                return False
            p = t["percent"]
            return (prev_battery >= p > e["percent"]) if t["direction"] == "below" else (prev_battery <= p < e["percent"])
        if tt == "boot":
            return et == "boot"
        if tt == "screen":
            return et == "screen" and e["on"] == (t["state"] == "on")
        if tt == "headset":
            return et == "headset" and e["connected"] == (t["state"] == "connected")
        if tt == "bluetooth_device":
            return (et == "bluetooth" and e["connected"] == (t["state"] == "connected")
                    and (not t["name"] or t["name"].lower() == e["name"].lower()))
        if tt == "wifi":
            return (et == "wifi" and e["connected"] == (t["state"] == "connected")
                    and (not t["ssid"] or t["ssid"] == e["ssid"]))
        if tt == "notification":
            if et != "notification" or e["package"] == OWN_PACKAGE:
                return False
            hay = f"{e['title']}\n{e['text']}".lower()
            return (not t["package"] or t["package"] == e["package"]) and (
                not t["text_contains"] or t["text_contains"].lower() in hay)
        if tt == "manual":
            return et == "manual" and e["automation_id"] == a["id"]
        if tt == "tile":
            return et == "tile" and e["slot"] == t["slot"]
        return False

    def condition_holds(self, c: dict) -> bool:
        s, ct = self.state, c["type"]
        if ct == "time_window":
            return in_window(s.now.strftime("%H:%M"), c["start"], c["end"])
        if ct == "day_of_week":
            return cat.DAYS[s.now.weekday()] in c["days"]
        if ct == "battery":
            return s.battery < c["percent"] if c["op"] == "below" else s.battery > c["percent"]
        if ct == "charging":
            return s.charging == c["is"]
        if ct == "ringer_mode":
            return s.ringer == c["mode"]
        if ct == "wifi_ssid":
            return (s.ssid == c["ssid"]) == c["connected"]
        return False

    # --- running --------------------------------------------------------------------------------
    def builtins(self, e: dict) -> dict[str, str]:
        s = self.state
        n = e if e["type"] == "notification" else {}
        return {
            "time": s.now.strftime("%H:%M"), "date": s.now.date().isoformat(), "day": DAY_NAMES[s.now.weekday()],
            "battery": str(s.battery), "charging": "yes" if s.charging else "no", "ssid": s.ssid or "",
            "notification_app": n.get("package", ""), "notification_title": n.get("title", ""),
            "notification_text": n.get("text", ""), "device_name": s.device_name,
        }

    def expand(self, item: dict, e: dict) -> dict:
        values = self.builtins(e)

        def sub(m: re.Match) -> str:
            name = m.group(1)
            return values.get(name, self.variables.get(name, m.group(0)))

        return {k: (PLACEHOLDER_RE.sub(sub, v) if k != "type" and isinstance(v, str) else v) for k, v in item.items()}

    def dispatch(self, e: dict) -> list[Record]:
        prev = self.last_battery
        if e["type"] == "battery":
            self.last_battery = e["percent"]
        out = []
        for a in self.automations:
            if not a["enabled"]:
                continue
            if any(self.matches(a, i, t, e, prev) for i, t in enumerate(a["triggers"])):
                out.append(self._run(a, e, 0))
        return out

    def _run(self, a: dict, e: dict, depth: int) -> Record:
        for c in a["conditions"]:
            if not self.condition_holds(c):
                return Record(a["id"], False, f"condition {c['type']} not met")
        rec = Record(a["id"], True, "ran")
        for raw in a["actions"]:
            x = self.expand(raw, e)
            if x["type"] == "set_variable":
                self.variables[x["name"]] = x["value"]
            elif x["type"] == "log":
                self.log.append(f"[{a['id']}] {x['message']}")
            elif x["type"] == "run_automation":
                target = next((b for b in self.automations if b["id"] == x["id"]), None)
                if target is not None and depth < MAX_DEPTH:
                    sub = self._run(target, e, depth + 1)
                    rec.actions += [f"{target['id']}>{s}" for s in sub.actions]
                elif target is not None:
                    self.log.append(f"[{a['id']}] run_automation nested deeper than {MAX_DEPTH}")
            rec.actions.append(fmt_action(x))
        return rec


# --- simulation ---------------------------------------------------------------------------------

def _timed_events(automations: list[dict], start: datetime, end: datetime) -> list[tuple[datetime, dict]]:
    """Time and interval firings in (start, end]. Intervals count from ``start`` (app launch)."""
    out = []
    for a in automations:
        if not a["enabled"]:
            continue
        for i, t in enumerate(a["triggers"]):
            if t["type"] == "time":
                h, m = map(int, t["at"].split(":"))
                day = start.replace(hour=0, minute=0, second=0, microsecond=0)
                while day <= end:
                    fire = day.replace(hour=h, minute=m)
                    if start < fire <= end and cat.DAYS[fire.weekday()] in t["days"]:
                        out.append((fire, {"type": "time_fired", "automation_id": a["id"], "trigger_index": i}))
                    day += timedelta(days=1)
            elif t["type"] == "interval":
                fire = start + timedelta(minutes=t["minutes"])
                while fire <= end:
                    out.append((fire, {"type": "interval_fired", "automation_id": a["id"], "trigger_index": i}))
                    fire += timedelta(minutes=t["minutes"])
    return out


def _at(start: datetime, text: str) -> datetime:
    """``"07:30"`` = that time on the start day; ``"d1 07:30"`` = one day later."""
    day = 0
    if " " in text:
        d, text = text.split()
        day = int(d.lstrip("d"))
    h, m = map(int, text.split(":"))
    return start.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=day)


def resolve(automations: list[dict], scenario: dict) -> list[dict]:
    """Expand a scenario into a flat, time-ordered list of ``{at, set, event}`` steps.

    Timed firings are inserted before user events in the same minute. The Kotlin parity test
    consumes this resolved list, so scheduling is defined once, here.
    """
    start = datetime.fromisoformat(scenario["start"])
    rows = [(_at(start, s["at"]), 1, i, s.get("set", {}), s.get("event")) for i, s in enumerate(scenario["steps"])]
    end = max([r[0] for r in rows] + [start])
    rows += [(at, 0, 0, {}, ev) for at, ev in _timed_events(automations, start, end)]
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    return [{"at": at.isoformat(timespec="minutes"), "set": changes, "event": ev} for at, _, _, changes, ev in rows]


def run_resolved(automations: list[dict], initial: dict, start: str, steps: list[dict]) -> tuple[list[str], list[str]]:
    state = State(now=datetime.fromisoformat(start), battery=initial.get("battery", 80),
                  charging=initial.get("charging", False), ringer=initial.get("ringer", "normal"),
                  ssid=initial.get("ssid"), device_name=initial.get("device_name", "Galaxy S26"))
    eng = Engine(automations, state)
    trace = []
    for step in steps:
        state.now = datetime.fromisoformat(step["at"])
        for k, v in step["set"].items():
            setattr(state, k, v)
        ev = step["event"]
        if ev is None:
            continue
        for r in eng.dispatch(ev):
            head = f"{state.now.strftime('%a %H:%M')} {fmt_event(ev)} -> {r.automation_id}"
            trace.append(f"{head} ran [{'; '.join(r.actions)}]" if r.ran else f"{head} skipped ({r.reason})")
    return trace, eng.log


def simulate(automations: list[dict], scenario: dict) -> tuple[list[str], list[str]]:
    """Replay a scenario. Returns (trace lines, activity-log lines)."""
    return run_resolved(automations, scenario.get("state", {}), scenario["start"], resolve(automations, scenario))


def load_scenario(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)
