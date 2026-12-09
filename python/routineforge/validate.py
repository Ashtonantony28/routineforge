"""Validate automations: JSON Schema first, then semantic lint (ADR 0004).

The schema catches shape errors. The lint catches specs that are well-formed but wrong on a phone:
an automation that can never fire, an action Android will block from the background, a loop.
Every rule has a stable code so the Kotlin validator, the AI repair prompt and the tests all speak
the same language. ``E`` codes reject the spec; ``W`` codes are shown but allowed.
"""

from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator

from . import catalogue as cat
from .schema import bundle_schema, full_schema

OWN_PACKAGE = "io.routineforge"
PLACEHOLDER_RE = re.compile(r"\{([a-z0-9_]+)\}")
MAX_TOTAL_WAIT_S = 600

RULES = {
    "E001": "Does not match schema v1",
    "E010": "Duplicate automation id in bundle",
    "E011": "time_window start equals end",
    "E012": "run_automation calls itself",
    "E013": "Total wait time exceeds 600 s",
    "E014": "open_app needs a package",
    "E015": "Notification trigger listens to RoutineForge itself (feedback loop)",
    "E021": "Charger trigger contradicts charging condition (never fires)",
    "E022": "Time trigger days never overlap the day_of_week condition (never fires)",
    "E023": "Time trigger falls outside every time_window condition (never fires)",
    "E026": "set_variable overwrites a built-in placeholder",
    "W012": "run_automation target is not in this bundle",
    "W016": "Placeholder is neither built-in nor set by set_variable",
    "W020": "Action opens a screen but a trigger fires in the background; it will appear as a tap-to-open notification",
    "W025": "GET webhook has a body; it will be ignored",
    "W030": "Another automation in the bundle fires on the same trigger and sets this to a different value",
    "W031": "Overwritten later in the same run with no wait in between; this action has no effect",
}


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str

    @property
    def severity(self) -> str:
        return "error" if self.code.startswith("E") else "warning"

    def __str__(self) -> str:
        return f"{self.code} {self.path}: {self.message}"


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    permissions: set[str] = field(default_factory=set)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def codes(self) -> list[str]:
        return sorted({i.code for i in self.issues})


@functools.cache
def _validator(kind: str) -> Draft202012Validator:
    return Draft202012Validator(bundle_schema() if kind == "bundle" else full_schema())


def _json_path(parts: Iterable[Any]) -> str:
    out = "$"
    for p in parts:
        out += f"[{p}]" if isinstance(p, int) else f".{p}"
    return out


def _schema_issues(doc: Any, kind: str) -> list[Issue]:
    issues = []
    schema = _validator(kind).schema
    for err in sorted(_validator(kind).iter_errors(doc), key=lambda e: list(map(str, e.absolute_path))):
        parts = list(err.absolute_path)
        inst = err.instance
        # anyOf over item types is noisy; re-validate against the one branch the "type" names.
        if err.validator == "anyOf" and isinstance(inst, dict) and len(parts) >= 2 and parts[-2] in cat.SECTIONS:
            section = str(parts[-2])
            known = {it.type for it in cat.SECTIONS[section]}
            if inst.get("type") not in known:
                issues.append(Issue("E001", _json_path(parts),
                                    f"unknown {section[:-1]} type {inst.get('type')!r}; expected one of {sorted(known)}"))
                continue
            sub = dict(schema["$defs"][f"{section[:-1]}_{inst['type']}"])
            for e in Draft202012Validator(sub).iter_errors(inst):
                issues.append(Issue("E001", _json_path(parts + list(e.absolute_path)), e.message))
            continue
        issues.append(Issue("E001", _json_path(parts), err.message))
    return issues


def _time_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(at: str, start: str, end: str) -> bool:
    """True if ``at`` is in [start, end); windows may wrap past midnight."""
    t, s, e = _time_minutes(at), _time_minutes(start), _time_minutes(end)
    return s <= t < e if s < e else (t >= s or t < e)


def setting_key(x: dict[str, Any]) -> str | None:
    """Which phone setting an action writes, or None if it writes none (W030/W031)."""
    t = x["type"]
    if t in ("dnd", "ringer_mode", "brightness", "auto_rotate"):
        return t
    if t == "volume":
        return f"volume:{x['stream']}"
    if t == "flashlight" and x["state"] != "toggle":
        return "flashlight"
    return None


def setting_value(x: dict[str, Any]) -> str:
    return json.dumps({k: v for k, v in x.items() if k != "type"}, sort_keys=True)


def final_settings(a: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for x in a["actions"]:
        k = setting_key(x)
        if k:
            out[k] = setting_value(x)
    return out


def _texts(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k != "type":
                yield from _texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _texts(v)


def lint(a: dict[str, Any], *, prefix: str = "$", bundle_ids: set[str] | None = None,
         bundle_vars: set[str] | None = None) -> Report:
    """Semantic rules over a schema-valid automation."""
    r = Report()
    p = prefix
    triggers, conditions, actions = a["triggers"], a["conditions"], a["actions"]

    for section, items in (("triggers", triggers), ("conditions", conditions), ("actions", actions)):
        for it in items:
            r.permissions.update(cat.item(section, it["type"]).permissions)

    defined_vars = {x["name"] for x in actions if x["type"] == "set_variable"} | (bundle_vars or set())
    background = any(cat.item("triggers", t["type"]).background for t in triggers)

    for i, c in enumerate(conditions):
        if c["type"] == "time_window" and c["start"] == c["end"]:
            r.issues.append(Issue("E011", f"{p}.conditions[{i}]", RULES["E011"]))

    total_wait = 0
    for i, x in enumerate(actions):
        ap = f"{p}.actions[{i}]"
        t = x["type"]
        if t == "run_automation":
            if x["id"] == a["id"]:
                r.issues.append(Issue("E012", ap, RULES["E012"]))
            elif bundle_ids is not None and x["id"] not in bundle_ids:
                r.issues.append(Issue("W012", ap, f"{RULES['W012']}: {x['id']}"))
        elif t == "wait":
            total_wait += x["seconds"]
        elif t == "open_app" and not x["package"]:
            r.issues.append(Issue("E014", ap, RULES["E014"]))
        elif t == "set_variable" and x["name"] in cat.BUILTIN_PLACEHOLDERS:
            r.issues.append(Issue("E026", ap, f"{RULES['E026']}: {x['name']}"))
        elif t == "webhook" and x["method"] == "GET" and x["body"]:
            r.issues.append(Issue("W025", ap, RULES["W025"]))
        if cat.item("actions", t).opens_ui and background:
            r.issues.append(Issue("W020", ap, RULES["W020"]))
        for text in _texts(x):
            for name in PLACEHOLDER_RE.findall(text):
                if name not in cat.BUILTIN_PLACEHOLDERS and name not in defined_vars:
                    r.issues.append(Issue("W016", ap, f"{RULES['W016']}: {{{name}}}"))
    last_write: dict[str, int] = {}
    for i, x in enumerate(actions):
        if x["type"] == "wait":
            last_write.clear()
            continue
        k = setting_key(x)
        if k is None:
            continue
        if k in last_write:
            r.issues.append(Issue("W031", f"{p}.actions[{last_write[k]}]", f"{RULES['W031']} ({k})"))
        last_write[k] = i
    if total_wait > MAX_TOTAL_WAIT_S:
        r.issues.append(Issue("E013", f"{p}.actions", f"{RULES['E013']} ({total_wait} s)"))

    for i, t in enumerate(triggers):
        if t["type"] == "notification" and t["package"] == OWN_PACKAGE:
            r.issues.append(Issue("E015", f"{p}.triggers[{i}]", RULES["E015"]))

    # Never-fires checks: a trigger is dead if a condition can never hold when it fires.
    charging = [c["is"] for c in conditions if c["type"] == "charging"]
    dows = [set(c["days"]) for c in conditions if c["type"] == "day_of_week"]
    windows = [c for c in conditions if c["type"] == "time_window"]
    for i, t in enumerate(triggers):
        tp = f"{p}.triggers[{i}]"
        if t["type"] == "charger" and charging:
            plugged = t["state"] == "connected"
            if any(want != plugged for want in charging):
                r.issues.append(Issue("E021", tp, RULES["E021"]))
        if t["type"] == "time":
            if any(not (set(t["days"]) & d) for d in dows):
                r.issues.append(Issue("E022", tp, RULES["E022"]))
            if any(c["start"] != c["end"] and not in_window(t["at"], c["start"], c["end"]) for c in windows):
                r.issues.append(Issue("E023", tp, RULES["E023"]))
    return r


def validate(doc: Any) -> Report:
    """Validate an automation or a bundle (detected from its ``schema`` field)."""
    kind = "bundle" if isinstance(doc, dict) and doc.get("schema") == cat.BUNDLE_ID else "automation"
    schema_issues = _schema_issues(doc, kind)
    if schema_issues:
        return Report(issues=schema_issues)
    if kind == "automation":
        return lint(doc)
    report = Report()
    autos = doc["automations"]
    ids = [a["id"] for a in autos]
    bundle_vars = {x["name"] for a in autos for x in a["actions"] if x["type"] == "set_variable"}
    seen: set[str] = set()
    for i, a in enumerate(autos):
        if a["id"] in seen:
            report.issues.append(Issue("E010", f"$.automations[{i}].id", f"{RULES['E010']}: {a['id']}"))
        seen.add(a["id"])
        sub = lint(a, prefix=f"$.automations[{i}]", bundle_ids=set(ids), bundle_vars=bundle_vars)
        report.issues += sub.issues
        report.permissions |= sub.permissions
    report.issues += conflicts(autos)
    return report


def conflicts(autos: list[dict[str, Any]]) -> list[Issue]:
    """W030: two enabled automations share an identical trigger and write one setting differently."""
    out = []
    finals = [final_settings(a) for a in autos]
    for i, a in enumerate(autos):
        for j in range(i + 1, len(autos)):
            b = autos[j]
            if not (a["enabled"] and b["enabled"]):
                continue
            if not any(t == u for t in a["triggers"] for u in b["triggers"]):
                continue
            for k in sorted(finals[i].keys() & finals[j].keys()):
                if finals[i][k] != finals[j][k]:
                    out.append(Issue("W030", f"$.automations[{j}]", f"{RULES['W030']}: {k} vs {a['id']}"))
    return out


def validate_path(path: Path) -> Report:
    return validate(json.loads(path.read_text(encoding="utf-8")))
