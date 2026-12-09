# Day simulator

`rf simulate` replays a scripted day of phone events through the reference engine
(`python/routineforge/engine.py`, ADR 0007) and prints every automation run, so you can see how a
whole library behaves together before installing it.

```bash
rf simulate examples/school-day.json            # the starter library on a Monday
rf simulate examples/school-day.json library/my-new.json --all   # add your own; show skipped runs
```

## Scenario format

```json
{
  "description": "A Monday on campus with the whole starter library installed.",
  "start": "2026-12-07T06:30",
  "state": {"battery": 88, "charging": true, "ringer": "normal", "ssid": "HOME-WIFI"},
  "library": ["morning-unplug", "hydrate", "..."],
  "automations": [],
  "steps": [
    {"at": "07:10", "set": {"charging": false}, "event": {"type": "charger", "connected": false}},
    {"at": "07:25", "set": {}, "event": {"type": "headset", "connected": true}}
  ]
}
```

- `library` names files in `library/`; `automations` holds inline automations; extra files on the
  command line are added too.
- `at` is `HH:MM` on the start day or `dN HH:MM` for N days later. `set` changes phone state before
  the event (battery, charging, ringer, ssid).
- Time and interval triggers need no steps: the simulator schedules them from the automations and
  interleaves them with your events. At the same minute, timed events run first.
- Event types: `charger`, `battery`, `boot`, `screen`, `headset`, `bluetooth`, `wifi`,
  `notification`, `manual`, `tile`, plus the generated `time_fired` / `interval_fired`.

## Reading the output

```
Mon 07:10 charger(connected=false) -> morning-unplug ran [dnd(mode=off); volume(stream=ring,percent=70); ...]
```

Each line is one automation matching one event, with the actions it would run after placeholders
are filled. `--all` also shows runs that matched but were skipped by a condition. Nested
`run_automation` calls appear with a `target>` prefix. A target skipped by its own conditions adds
no `target>` lines, which is how the simulator showed `leave-the-house` calling `leave-home` at
18:00 and getting nothing back (its 06:00-12:00 window).

## Parity with the phone

`tools/build_scenarios.py` writes resolved scenarios and their traces to
`tests/fixtures/scenarios/`. `ScenarioParityTest` replays them through the Kotlin engine and must
match line for line. Regenerating them is a reviewed change.
