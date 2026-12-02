# 0002: The Python catalogue is the single source of truth

- Status: Accepted
- Date: 2026-12-02

## Decision
`python/routineforge/catalogue.py` lists every trigger, condition and action with typed fields.
`rf schema --write` generates the JSON Schemas, `schema/catalogue.json`, the structured-output
schema and the generator system prompt. The Kotlin engine reads `catalogue.json` at runtime for
validation and a unit test checks every action has exactly one implementation.

## Consequences
Adding an action = one catalogue entry + one Kotlin executor branch; tests fail until both exist.
