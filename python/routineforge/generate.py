"""Turn a plain-English request into a validated automation with Claude (ADR 0006).

Pipeline: one structured-output call constrained by ``schema.structured_schema()`` -> full schema +
semantic lint -> if there are errors, one repair turn that hands Claude the exact error codes ->
validate again. The caller gets the spec, the validation report and how many calls it took.

Model defaults to Claude Opus 5.5 with adaptive thinking at medium effort; server-side refusal
fallbacks are on so a classifier decline is retried on another model instead of failing.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

from . import catalogue as cat
from .schema import structured_schema
from .validate import RULES, Report, validate

MODEL = os.environ.get("ROUTINEFORGE_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("ROUTINEFORGE_EFFORT", "medium")
MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Package names on a stock Galaxy S26 (One UI) plus common installs. Hints only: the user's phone
# may differ, and an unknown package just fails to open with a notification saying so.
PACKAGE_HINTS = {
    "Samsung Clock": "com.sec.android.app.clockpackage",
    "Samsung Camera": "com.sec.android.app.camera",
    "Samsung Notes": "com.samsung.android.app.notes",
    "Samsung Health": "com.sec.android.app.shealth",
    "Samsung Messages": "com.samsung.android.messaging",
    "Samsung Internet": "com.sec.android.app.sbrowser",
    "Samsung Wallet": "com.samsung.android.spay",
    "Phone (Samsung)": "com.samsung.android.dialer",
    "Calendar (Samsung)": "com.samsung.android.calendar",
    "My Files": "com.sec.android.app.myfiles",
    "Gallery": "com.sec.android.gallery3d",
    "Chrome": "com.android.chrome",
    "Gmail": "com.google.android.gm",
    "Google Maps": "com.google.android.apps.maps",
    "YouTube": "com.google.android.youtube",
    "YouTube Music": "com.google.android.apps.youtube.music",
    "Spotify": "com.spotify.music",
    "WhatsApp": "com.whatsapp",
    "Discord": "com.discord",
    "Slack": "com.Slack",
    "Microsoft Teams": "com.microsoft.teams",
    "Outlook": "com.microsoft.office.outlook",
    "Instagram": "com.instagram.android",
    "Uber": "com.ubercab",
    "D2L Brightspace Pulse": "com.d2l.brightspace.student.android",
}


def _catalogue_text() -> str:
    lines = []
    for section, items in cat.SECTIONS.items():
        lines.append(f"\n{section.upper()}")
        for it in items:
            fields = ", ".join(
                f"{f.name}:{f.kind}"
                + (f"[{'|'.join(f.enum)}]" if f.enum else "")
                + (f"({f.min}..{f.max})" if f.min is not None else "")
                for f in it.fields
            )
            flags = []
            if it.permissions:
                flags.append("needs " + ", ".join(it.permissions))
            if it.opens_ui:
                flags.append("opens a screen")
            if section == "triggers" and not it.background:
                flags.append("user-initiated")
            extra = f"  ({'; '.join(flags)})" if flags else ""
            lines.append(f"- {it.type}: {it.doc} Fields: {fields or 'none'}{extra}")
    return "\n".join(lines)


def system_prompt() -> str:
    hints = "\n".join(f"- {k}: {v}" for k, v in PACKAGE_HINTS.items())
    rules = "\n".join(f"- {k}: {v}" for k, v in RULES.items())
    return f"""You write automations for RoutineForge, an Android app running on the user's Samsung Galaxy S26 (Android 16, One UI). You reply with exactly one automation as JSON matching the provided schema; the app imports it as-is.

How an automation runs: when ANY trigger fires and EVERY condition holds, the actions run in order. Conditions are optional. Every field of every item is required; use an empty string where a field allows "empty = any".

Catalogue (the only triggers, conditions and actions that exist):
{_catalogue_text()}

Placeholders: text fields may contain {{name}} placeholders. Built-ins: {", ".join(cat.BUILTIN_PLACEHOLDERS)}. Any other name must be set earlier with set_variable.

Writing rules:
- Map the request faithfully. Do not add actions the user did not ask for, except a short confirming notify when the result would otherwise be invisible.
- Android does not let ordinary apps toggle Wi-Fi, mobile data, airplane mode or Bluetooth. If asked, use open_settings with the matching panel and say so in the description.
- Actions that open a screen (open_app, open_url, open_settings, set_alarm, set_timer) are shown as a tap-to-open notification when a background trigger fires them; prefer a manual or tile trigger for those, unless the request is clearly background.
- time triggers use 24-hour HH:MM; "weekdays" = mon-fri, "weekends" = sat, sun, "every day" = all seven.
- id: kebab-case from the name. schema: "{cat.SCHEMA_ID}". enabled: true. tags: 1-3 short kebab-case topics.
- If part of the request is impossible with this catalogue, build the closest useful automation and state the gap in the description.

Validator rules your output is checked against (E = rejected, W = warning):
{rules}

Common package names on this phone:
{hints}
"""


class _Messages(Protocol):
    def create(self, **kwargs: Any) -> Any: ...


@dataclass
class Attempt:
    text: str
    report: Report
    stop_reason: str


@dataclass
class Result:
    request: str
    spec: dict[str, Any] | None
    report: Report
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.spec is not None and self.report.ok


class RefusedError(RuntimeError):
    pass


def _text_of(response: Any) -> str:
    return "".join(b.text for b in response.content if getattr(b, "type", None) == "text")


def _parse(text: str) -> tuple[dict[str, Any] | None, Report]:
    from .validate import Issue

    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        return None, Report(issues=[Issue("E001", "$", f"not JSON: {e}")])
    return doc, validate(doc)


def _repair_message(report: Report) -> str:
    listed = "\n".join(f"- {i}" for i in report.errors)
    return (
        "The RoutineForge validator rejected that automation:\n"
        f"{listed}\n"
        "Return the corrected automation as JSON. Keep everything that was not wrong."
    )


class Generator:
    def __init__(self, client: Any | None = None, *, model: str = MODEL, effort: str = EFFORT,
                 max_repairs: int = 1) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.effort = effort
        self.max_repairs = max_repairs
        self._system = [{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}]
        self._format = {"type": "json_schema", "schema": structured_schema()}

    def _call(self, messages: list[dict[str, Any]]) -> Any:
        return self.client.beta.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort, "format": self._format},
            system=self._system,
            messages=messages,
        )

    def generate(self, request: str) -> Result:
        messages: list[dict[str, Any]] = [{"role": "user", "content": request}]
        result = Result(request=request, spec=None, report=Report())
        for attempt in range(self.max_repairs + 1):
            response = self._call(messages)
            if response.stop_reason == "refusal":
                raise RefusedError(f"Claude declined: {getattr(response, 'stop_details', None)}")
            text = _text_of(response)
            spec, report = _parse(text)
            result.attempts.append(Attempt(text=text, report=report, stop_reason=response.stop_reason))
            result.spec, result.report = spec, report
            if report.ok or attempt == self.max_repairs:
                break
            # Append the full content (thinking blocks included) so the repair turn stays valid.
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": _repair_message(report)})
        return result
