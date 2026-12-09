# 0007: A Python reference engine and day simulator, checked against Kotlin on traces

- Status: Accepted
- Date: 2026-12-09

## Context
The validator (ADR 0004) proves each automation is well formed and can fire, but not how a whole
library behaves together across a day: two automations on one trigger, a `run_automation` target
whose own conditions silently skip it, timed triggers interleaving with phone events. Those bugs only
showed up on the phone, where there is no emulator in CI (no KVM) and no way to replay a day.

## Decision
`python/routineforge/engine.py` is a pure-Python reference of the phone engine: trigger matching
(including battery edge crossings and interval/time alarms), condition evaluation, placeholder
expansion, variables, nested `run_automation` with a depth cap of 4. `rf simulate` replays a
scenario (start state plus timed events, see `docs/SIMULATOR.md`) and prints every run.

`tools/build_scenarios.py` writes resolved scenarios plus the expected trace to
`tests/fixtures/scenarios/`. The Kotlin engine (`ScenarioParityTest`) replays the same resolved
steps against fake platform/state and must produce the identical trace line for every step, the
same golden-model habit as the validators.

## Consequences
- Library-level behaviour is testable in CI on both runtimes. The first run found a real bug:
  `leave-the-house` calls `leave-home`, whose 06:00-12:00 window makes it a no-op in the evening.
- Engine changes must update both engines and regenerate scenarios (a reviewed change).
- The simulator models the engine, not Android: Doze delays, One UI killing the service and
  permission denials are still only checked on the phone.
