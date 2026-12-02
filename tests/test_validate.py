"""M1: the validator reports exactly the expected codes on the shared fixtures."""

import json

import pytest

from routineforge.validate import RULES, in_window, validate

from .conftest import ROOT

EXPECTED = json.loads((ROOT / "tests/fixtures/expected.json").read_text())


@pytest.mark.parametrize("rel", sorted(EXPECTED))
def test_fixture_codes(rel):
    report = validate(json.loads((ROOT / "tests/fixtures" / rel).read_text()))
    assert report.codes() == EXPECTED[rel], [str(i) for i in report.issues]
    assert report.ok == rel.startswith("valid/")


def test_every_rule_has_a_fixture():
    covered = {c for codes in EXPECTED.values() for c in codes}
    assert covered == set(RULES)


@pytest.mark.parametrize("path", sorted((ROOT / "library").glob("*.json")) + [ROOT / "bundles/starter-library.json"],
                         ids=lambda p: p.name)
def test_library_is_valid(path):
    report = validate(json.loads(path.read_text()))
    assert report.ok, [str(i) for i in report.errors]


def test_library_size():
    assert len(list((ROOT / "library").glob("*.json"))) >= 50


@pytest.mark.parametrize("at,start,end,inside", [
    ("08:00", "08:00", "17:00", True), ("17:00", "08:00", "17:00", False),
    ("23:30", "22:00", "02:00", True), ("01:59", "22:00", "02:00", True), ("12:00", "22:00", "02:00", False),
])
def test_in_window(at, start, end, inside):
    assert in_window(at, start, end) is inside


def test_unknown_type_message_is_specific():
    doc = json.loads((ROOT / "tests/fixtures/invalid/unknown-action.json").read_text())
    [issue] = validate(doc).issues
    assert "toggle_wifi" in issue.message and issue.path == "$.actions[0]"


def test_permissions_collected():
    doc = json.loads((ROOT / "library/bedtime-wind-down.json").read_text())
    assert validate(doc).permissions == {"exact_alarm", "write_settings", "dnd_access", "post_notifications"}
