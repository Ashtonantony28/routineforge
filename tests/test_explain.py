"""Plain-English renderer: golden texts, full catalogue coverage, CLI."""

import json

from routineforge import catalogue as cat
from routineforge.cli import main
from routineforge.explain import days_phrase, duration, explain


def test_golden_is_current(root):
    for case in json.loads((root / "tests/fixtures/explain-golden.json").read_text(encoding="utf-8")):
        assert explain(case["automation"]) == case["text"]


def test_every_catalogue_type_is_covered(root):
    seen = set()
    for case in json.loads((root / "tests/fixtures/explain-golden.json").read_text(encoding="utf-8")):
        for section in cat.SECTIONS:
            seen |= {(section, x["type"]) for x in case["automation"][section]}
    want = {(s, it.type) for s, items in cat.SECTIONS.items() for it in items}
    assert want - seen == set()
    assert {(s, t) for s, d in cat.SAY.items() for t in d} == want


def test_helpers():
    assert days_phrase(cat.DAYS) == "every day"
    assert days_phrase(["fri", "mon", "tue", "wed", "thu"]) == "on weekdays"
    assert days_phrase(["sun", "mon"]) == "on Mon and Sun"
    assert duration(3725) == "1 h 2 min 5 s" and duration(1500) == "25 min"


def test_cli_explain(root, capsys):
    assert main(["explain", str(root / "library/pomodoro.json")]) == 0
    assert "start a 25 min timer" in capsys.readouterr().out
