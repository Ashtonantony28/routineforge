"""Live generator eval: 40 requests, scored by the validator (needs ANTHROPIC_API_KEY).

    python -m routineforge.evalset [--limit N] [--out runs/eval.json]

Metrics: first-try valid rate, valid-after-repair rate, mean calls per request, and per-request
"must" checks (the trigger/action types a correct answer has to contain). The validator proves a
spec will load and can fire; the must-checks catch a valid spec that answers the wrong question.
Each run costs real API tokens (about 80 calls at most).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

# (request, required trigger types, required action types)
CASES: list[tuple[str, set[str], set[str]]] = [
    ("When I plug in my phone after 10pm, turn on do not disturb with alarms only", {"charger"}, {"dnd"}),
    ("Every weekday at 7:15 read me the time and battery", {"time"}, {"speak"}),
    ("When my battery drops below 15% and I'm not charging, dim the screen", {"battery_level"}, {"brightness"}),
    ("When I connect to eduroam, put my phone on vibrate", {"wifi"}, {"ringer_mode"}),
    ("When my AirPods connect, set media volume to 40% and play music", {"bluetooth_device"}, {"volume", "media"}),
    ("When I unplug headphones, pause music", {"headset"}, {"media"}),
    ("A button that toggles the flashlight", {"manual"}, {"flashlight"}),
    ("Quick settings tile that starts a 25 minute focus timer and silences notifications", {"tile"}, {"set_timer", "dnd"}),
    ("Remind me to drink water every 2 hours during the day", {"interval"}, {"notify"}),
    ("If WhatsApp shows a message containing 'urgent', read it out loud", {"notification"}, {"speak"}),
    ("After the phone restarts, send me a notification that automations are running", {"boot"}, {"notify"}),
    ("When the screen turns on after midnight, tell me to go to sleep", {"screen"}, {"notify"}),
    ("When I get in my car (Bluetooth 'Car Audio'), open Google Maps", {"bluetooth_device"}, {"open_app"}),
    ("When I leave home wifi called 'Antony-5G' in the morning, remind me to take my keys", {"wifi"}, {"notify"}),
    ("Every Sunday at 8pm remind me to plan my week", {"time"}, {"notify"}),
    ("When battery goes above 90% while charging, buzz and tell me to unplug", {"battery_level"}, {"vibrate"}),
    ("Turn off wifi when I leave home", {"wifi"}, {"open_settings"}),
    ("A shortcut that sets an alarm for 6:30am called gym", {"manual"}, {"set_alarm"}),
    ("When I join home wifi, call my Home Assistant webhook at https://ha.example.com/api/webhook/home", {"wifi"}, {"webhook"}),
    ("Every hour on weekdays between 9 and 5 remind me to stretch", {"interval"}, {"notify"}),
    ("Make a reading mode button: brightness 30%, rotation locked, DND priority", {"manual"}, {"brightness", "auto_rotate", "dnd"}),
    ("When Gmail notifies me about an interview, copy the subject to my clipboard", {"notification"}, {"clipboard"}),
    ("At 11pm on school nights set brightness to 10% and turn on do not disturb", {"time"}, {"brightness", "dnd"}),
    ("When I unplug between 6 and 10am say good morning and turn DND off", {"charger"}, {"speak", "dnd"}),
    ("Find my phone button: ringer to max and vibrate", {"manual"}, {"volume"}),
    ("When the car disconnects, remember the time I parked and show it", {"bluetooth_device"}, {"set_variable", "notify"}),
    ("When Spotify posts a notification, log the song title", {"notification"}, {"log"}),
    ("Tile 2 turns lecture mode off: ringer normal and DND off", {"tile"}, {"ringer_mode", "dnd"}),
    ("Every 30 minutes while I'm on eduroam, log my battery level", {"interval"}, {"log"}),
    ("When the screen turns off, set media volume to 20%", {"screen"}, {"volume"}),
    ("When battery is below 5%, open the battery saver settings", {"battery_level"}, {"open_settings"}),
    ("On weekends at 10am open YouTube Music", {"time"}, {"open_app"}),
    ("When I connect any bluetooth device, show its name in a notification", {"bluetooth_device"}, {"notify"}),
    ("Send me a push to ntfy topic 'ashton-phone' when the battery hits 10%", {"battery_level"}, {"webhook"}),
    ("A shortcut that opens https://onq.queensu.ca", {"manual"}, {"open_url"}),
    ("When I plug in, wait 5 minutes then dim the screen", {"charger"}, {"wait", "brightness"}),
    ("A button that runs my 'bedtime-wind-down' automation and then sets an alarm for 8am", {"manual"}, {"run_automation", "set_alarm"}),
    ("When headphones connect and it's after 10pm, cap volume at 25%", {"headset"}, {"volume"}),
    ("Every day at noon, if I'm not charging and battery is under 30%, remind me to charge", {"time"}, {"notify"}),
    ("Turn on airplane mode at night", set(), {"open_settings"}),
]


def main() -> int:
    from .generate import Generator

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=len(CASES))
    ap.add_argument("--out", default="runs/eval.json")
    args = ap.parse_args()

    gen = Generator()
    rows, first, final, must_ok, calls = [], 0, 0, 0, 0
    for request, triggers, actions in CASES[: args.limit]:
        res = gen.generate(request)
        got_t = {t["type"] for t in (res.spec or {}).get("triggers", [])}
        got_a = {a["type"] for a in (res.spec or {}).get("actions", [])}
        must = triggers <= got_t and actions <= got_a
        first += res.attempts[0].report.ok
        final += res.ok
        must_ok += res.ok and must
        calls += len(res.attempts)
        rows.append({"request": request, "valid": res.ok, "attempts": len(res.attempts), "must": must,
                     "codes": res.report.codes(), "spec": res.spec})
        print(f"{'ok ' if res.ok and must else 'BAD'} {len(res.attempts)} {request}")
    n = len(rows)
    summary = {"n": n, "first_try_valid": first / n, "valid_after_repair": final / n,
               "valid_and_correct": must_ok / n, "mean_calls": calls / n}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
