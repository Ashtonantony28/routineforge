"""M2: the generator pipeline, exercised offline with a scripted stand-in for the Claude client.

The scripted responses below are hand-written to drive each branch (first-try success, one repair,
refusal, non-JSON). They are not recordings of real model output; the live check is
``python -m routineforge.evalset`` with an API key.
"""

import json
from types import SimpleNamespace as NS

import pytest

from routineforge import catalogue as cat
from routineforge.generate import FALLBACK_BETA, Generator, RefusedError, system_prompt

GOOD = {
    "schema": "routineforge/v1", "id": "night-charge", "name": "Night charge", "description": "Quiet when plugged in at night.",
    "enabled": True, "tags": ["sleep"],
    "triggers": [{"type": "charger", "state": "connected"}],
    "conditions": [{"type": "time_window", "start": "22:00", "end": "06:00"}],
    "actions": [{"type": "dnd", "mode": "alarms"}],
}
BAD = dict(GOOD, conditions=[{"type": "charging", "is": False}])  # E021: contradicts the charger trigger


def response(text, stop="end_turn"):
    return NS(content=[NS(type="thinking", thinking="", signature="sig"), NS(type="text", text=text)],
              stop_reason=stop, stop_details=None)


class ScriptedClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(json.loads(json.dumps(kwargs, default=lambda o: "<content>")))
        return self.responses.pop(0)


def test_first_try_success_and_request_shape():
    client = ScriptedClient(response(json.dumps(GOOD)))
    res = Generator(client).generate("When I plug in at night, go quiet")
    assert res.ok and res.spec == GOOD and len(res.attempts) == 1
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["output_config"]["effort"] == "medium"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_repair_turn_carries_error_codes_and_full_content():
    client = ScriptedClient(response(json.dumps(BAD)), response(json.dumps(GOOD)))
    res = Generator(client).generate("x")
    assert res.ok and len(res.attempts) == 2
    assert res.attempts[0].report.codes() == ["E021"]
    msgs = client.calls[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[1]["content"] == ["<content>", "<content>"]  # thinking + text blocks replayed as-is
    assert "E021" in msgs[2]["content"]


def test_gives_up_after_one_repair():
    client = ScriptedClient(response(json.dumps(BAD)), response(json.dumps(BAD)))
    res = Generator(client).generate("x")
    assert not res.ok and len(res.attempts) == 2 and res.spec == BAD


def test_non_json_is_reported_then_repaired():
    client = ScriptedClient(response("sorry"), response(json.dumps(GOOD)))
    res = Generator(client).generate("x")
    assert res.ok and res.attempts[0].report.codes() == ["E001"]


def test_refusal_raises():
    client = ScriptedClient(response("", stop="refusal"))
    with pytest.raises(RefusedError):
        Generator(client).generate("x")


def test_system_prompt_lists_whole_catalogue_and_rules():
    text = system_prompt()
    for items in cat.SECTIONS.values():
        for it in items:
            assert f"- {it.type}:" in text
    for code in ("E013", "W020"):
        assert code in text
    assert "Galaxy S26" in text
