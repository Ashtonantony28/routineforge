# RoutineForge

**Describe an automation in one sentence; get a validated automation running on your Android phone.**
Built for the Samsung Galaxy S26 (Android 16, One UI), works on any Android 12+ phone.

```
"When I plug in after 10pm, go silent and dim the screen"
        │  Claude (structured output, schema v1)
        ▼
{ "triggers":[{"type":"charger","state":"connected"}],
  "conditions":[{"type":"time_window","start":"22:00","end":"03:00"}],
  "actions":[{"type":"dnd","mode":"alarms"},{"type":"brightness","mode":"manual","percent":5}] }
        │  validator: schema + 16 semantic rules (never-fires, loops, conflicts, background limits)
        ▼
routineforge://import?d=ZVHRSgQx…   ← tap on the phone, or scan the QR code
        │  RoutineForge app re-validates, shows permissions, installs
        ▼
Engine on the phone: trigger → conditions → actions
```

## Why its own app?

Samsung Modes & Routines can't import anything, and Tasker/MacroDroid file formats are undocumented,
so generated files break silently. RoutineForge owns the format end to end: every field Claude can
write is one the phone is guaranteed to run, and both sides are tested in CI. See
[ADR 0001](docs/adr/0001-own-runtime-not-modes-and-routines.md).

## What's in the box

| Part | Where | What it does |
|---|---|---|
| Catalogue + schema | `python/routineforge/catalogue.py`, `schema/` | 12 triggers, 6 conditions, 21 actions; JSON Schema generated from one table |
| Validator | `python/routineforge/validate.py`, `android/engine/…/Validator.kt` | Twin validators with identical rule codes, checked on 31 shared fixtures; flags automations fighting over a setting (W030) and dead writes (W031) |
| AI generator | `python/routineforge/generate.py`, `android/app/…/ai/PhoneGenerator.kt` | Claude Opus 5.5 + structured outputs + one repair turn, from the CLI or on the phone |
| Starter library | `library/` (50 files), `bundles/starter-library.json` | Sleep, school, driving, battery, home, notifications, focus |
| Day simulator | `python/routineforge/engine.py`, `rf simulate` | Replays a scripted day through the whole library; Kotlin engine matches the trace line for line ([docs/SIMULATOR.md](docs/SIMULATOR.md)) |
| Plain-English explain | `python/routineforge/explain.py`, `android/engine/…/Explain.kt` | One generated sentence per automation, shown in the gallery, import preview and app |
| Gallery | `rf gallery` → GitHub Pages | One card + QR code per automation, and the `/i/` import page |
| Android app | `android/app` | Import, permission checklist, triggers, quick-settings tiles, home-screen shortcuts, log |

![Gallery](docs/img/gallery.png)

## Use it

```bash
pip install -e '.[dev]'
rf validate library/                       # 50/50 valid
rf pack library/bedtime-wind-down.json --qr bedtime.png
rf explain library/pomodoro.json           # "When you tap \"Pomodoro\": turn Do Not Disturb on ..."
rf simulate examples/school-day.json       # replay a Monday through the starter library
export ANTHROPIC_API_KEY=…                 # only for generation
rf generate "every weekday at 7:15 read me the time and battery"
rf generate --file my-ideas.txt --out library/mine/
python -m routineforge.evalset             # live eval: 40 requests scored by the validator
```

Phone setup: [docs/PHONE-SETUP.md](docs/PHONE-SETUP.md).

## Verify

| What | Command |
|---|---|
| Schema files current, library valid, Python tests | `rf schema && rf validate library bundles -q && pytest -q` |
| Kotlin engine (parity with Python on validator fixtures, day traces and explain text) | `cd android && ./gradlew :engine:test` |
| App unit tests + debug APK | `cd android && ./gradlew :app:testDebugUnitTest :app:assembleDebug` |

## Honest limits

- No emulator run: the build machine has no KVM, so the app is tested through JVM unit tests and the
  engine; on-phone behaviour (One UI killing the background service, permission prompts) is checked
  on the device.
- The 50 library automations were written by Claude while building the project and checked by the
  validator; the generator's offline tests use scripted responses, not recordings. Run the eval
  with a key for real numbers.
- Ordinary apps can't toggle Wi-Fi, mobile data or airplane mode on Android 16; those requests become
  a tap-to-open settings panel.
- Screens can't be opened from the background on Android 10+; background triggers that open an app
  post a tap-to-open notification instead (validator warning W020).
- The debug APK is ~66 MB, mostly the Anthropic Java SDK used for on-phone generation.
