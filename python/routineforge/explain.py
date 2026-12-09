"""Plain-English rendering of an automation (gallery cards, ``rf explain``, the phone's summary).

Phrases come from ``catalogue.SAY`` (ADR 0002) so Python and Kotlin (``Explain.kt``) render the
same text; ``tests/fixtures/explain-golden.json`` pins it for every library automation.
"""

from __future__ import annotations

from typing import Any

from routineforge import catalogue as cat

MAX_TEXT = 60
DAY_NAMES = {"mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat", "sun": "Sun"}


def _kinds(section: str, type_: str) -> dict[str, str]:
    return {f.name: f.kind for f in cat.item(section, type_).fields}


def english_list(parts: list[str], word: str) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + f" {word} " + parts[-1]


def days_phrase(days: list[str]) -> str:
    ordered = [d for d in cat.DAYS if d in days]
    if len(ordered) == 7:
        return "every day"
    if ordered == cat.DAYS[:5]:
        return "on weekdays"
    if ordered == cat.DAYS[5:]:
        return "on weekends"
    return "on " + english_list([DAY_NAMES[d] for d in ordered], "and")


def duration(s: int) -> str:
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    parts = [f"{v} {u}" for v, u in ((h, "h"), (m, "min"), (sec, "s")) if v]
    return " ".join(parts)


def quote(s: str) -> str:
    if len(s) > MAX_TEXT:
        s = s[: MAX_TEXT - 3] + "..."
    return f'"{s}"'


def fmt(value: Any, kind: str, spec: str) -> str:
    if spec == "02":
        return f"{value:02d}"
    if spec == "dur":
        return duration(value)
    if kind == "days":
        return days_phrase(value)
    if kind == "enum":
        return str(value).replace("_", " ")
    if kind == "str":
        return quote(value)
    if kind == "url":
        u = value.removeprefix("https://")
        return u if len(u) <= MAX_TEXT else u[: MAX_TEXT - 3] + "..."
    if kind == "bool":
        return "yes" if value else "no"
    return str(value)


def _split_top(s: str, sep: str) -> int:
    depth = 0
    for i, ch in enumerate(s):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == sep and depth == 0:
            return i
    return -1


def render(template: str, item: dict[str, Any], kinds: dict[str, str]) -> str:
    out, i = [], 0
    while i < len(template):
        ch = template[i]
        if ch != "{":
            out.append(ch)
            i += 1
            continue
        depth, j = 0, i
        while True:
            if template[j] == "{":
                depth += 1
            elif template[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(_expr(template[i + 1:j], item, kinds))
        i = j + 1
    return "".join(out)


def _expr(e: str, item: dict[str, Any], kinds: dict[str, str]) -> str:
    q = _split_top(e, "?")
    if q < 0:
        name, _, spec = e.partition(":")
        return fmt(item[name], kinds[name], spec)
    head, branches = e[:q], e[q + 1:]
    bar = _split_top(branches, "|")
    yes, no = branches[:bar], branches[bar + 1:]
    if "=" in head:
        name, want = head.split("=", 1)
        hit = str(item[name]) == want
    else:
        v = item[head]
        hit = bool(v) if not isinstance(v, str) else v != ""
    return render(yes if hit else no, item, kinds)


def phrase(section: str, item: dict[str, Any]) -> str:
    return render(cat.SAY[section][item["type"]], item, _kinds(section, item["type"]))


def explain(a: dict[str, Any]) -> str:
    when = english_list([phrase("triggers", t) for t in a["triggers"]], "or")
    cond = english_list([phrase("conditions", c) for c in a["conditions"]], "and")
    do = ", then ".join(phrase("actions", x) for x in a["actions"])
    s = f"When {when}" + (f", if {cond}" if cond else "") + f": {do}."
    return s if a["enabled"] else "(Off) " + s
