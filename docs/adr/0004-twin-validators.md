# 0004: Two validators, one set of rule codes, checked against shared fixtures

- Status: Accepted
- Date: 2026-12-02

## Decision
Python (`routineforge.validate`) validates before anything is shared; Kotlin (`engine.Validator`)
re-validates on the phone at import. Both emit the same codes (E001-E026, W012-W025).
`tests/fixtures/expected.json` lists the codes each fixture must produce; both test suites assert
exact equality (the golden-model habit from the hardware projects).

## Consequences
A rule change touches both validators and a fixture, or CI fails.
