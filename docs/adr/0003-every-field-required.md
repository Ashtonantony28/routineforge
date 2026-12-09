# 0003: Every field of every item is required

- Status: Accepted
- Date: 2026-12-02

## Decision
No optional fields and no runtime defaults. "Any" is expressed as an empty string where the field
documents it (e.g. `bluetooth_device.name = ""`).

## Consequences
What Claude writes is exactly what runs; structured outputs can mark every property required;
specs are a little more verbose.
