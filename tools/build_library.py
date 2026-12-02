"""Write the starter library (library/*.json) from compact definitions.

These 50 automations were written by Claude while building the project (no API key was available
for the generator at the time), then checked by the same validator the generator uses. Editing a
file by hand is fine; re-running this script overwrites the library, so do that as a reviewed change.

    python tools/build_library.py && rf validate library/
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "library"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
WEEKEND = ["sat", "sun"]
ALL = WEEKDAYS + WEEKEND


# --- item helpers -----------------------------------------------------------------------------
def time(at, days=ALL): return {"type": "time", "at": at, "days": list(days)}
def interval(m): return {"type": "interval", "minutes": m}
def charger(s): return {"type": "charger", "state": s}
def battery_level(d, p): return {"type": "battery_level", "direction": d, "percent": p}
def boot(): return {"type": "boot"}
def screen(s): return {"type": "screen", "state": s}
def headset(s): return {"type": "headset", "state": s}
def bt(name, s): return {"type": "bluetooth_device", "name": name, "state": s}
def wifi(ssid, s): return {"type": "wifi", "ssid": ssid, "state": s}
def notif(pkg, text=""): return {"type": "notification", "package": pkg, "text_contains": text}
def manual(label): return {"type": "manual", "label": label}
def tile(slot): return {"type": "tile", "slot": slot}

def window(a, b): return {"type": "time_window", "start": a, "end": b}
def dow(days): return {"type": "day_of_week", "days": list(days)}
def batt(op, p): return {"type": "battery", "op": op, "percent": p}
def charging(v): return {"type": "charging", "is": v}
def ringer_is(m): return {"type": "ringer_mode", "mode": m}
def on_wifi(ssid, c=True): return {"type": "wifi_ssid", "ssid": ssid, "connected": c}

def notify(t, x): return {"type": "notify", "title": t, "text": x}
def speak(x): return {"type": "speak", "text": x}
def vibrate(p="short"): return {"type": "vibrate", "pattern": p}
def torch(s): return {"type": "flashlight", "state": s}
def ringer(m): return {"type": "ringer_mode", "mode": m}
def dnd(m): return {"type": "dnd", "mode": m}
def volume(s, p): return {"type": "volume", "stream": s, "percent": p}
def bright(mode, p=50): return {"type": "brightness", "mode": mode, "percent": p}
def rotate(e): return {"type": "auto_rotate", "enabled": e}
def open_app(pkg): return {"type": "open_app", "package": pkg}
def open_url(u): return {"type": "open_url", "url": u}
def panel(p): return {"type": "open_settings", "panel": p}
def alarm(h, m, label): return {"type": "set_alarm", "hour": h, "minute": m, "label": label}
def timer(s, label): return {"type": "set_timer", "seconds": s, "label": label}
def clip(x): return {"type": "clipboard", "text": x}
def hook(method, url, body=""): return {"type": "webhook", "method": method, "url": url, "body": body}
def media(c): return {"type": "media", "command": c}
def setvar(n, v): return {"type": "set_variable", "name": n, "value": v}
def wait(s): return {"type": "wait", "seconds": s}
def run(i): return {"type": "run_automation", "id": i}
def log(m): return {"type": "log", "message": m}


def A(id, name, desc, tags, triggers, actions, conditions=(), enabled=True):  # noqa: N802
    return {"schema": "routineforge/v1", "id": id, "name": name, "description": desc,
            "enabled": enabled, "tags": list(tags), "triggers": list(triggers),
            "conditions": list(conditions), "actions": list(actions)}


SPOTIFY, YTM, MAPS = "com.spotify.music", "com.google.android.apps.maps", "com.google.android.apps.maps"
CLOCK, NOTES, CAMERA = "com.sec.android.app.clockpackage", "com.samsung.android.app.notes", "com.sec.android.app.camera"
CAL = "com.samsung.android.calendar"
HOME_WIFI, CAMPUS_WIFI = "HOME-WIFI", "eduroam"  # edit to your own network names

LIBRARY = [
    # --- sleep & mornings -----------------------------------------------------------------------
    A("bedtime-wind-down", "Bedtime wind-down", "At 23:00 on school nights, dims the screen, turns on DND (alarms only) and reminds you to plug in.",
      ["sleep"], [time("23:00", ["sun", "mon", "tue", "wed", "thu"])],
      [bright("manual", 15), dnd("alarms"), notify("Wind down", "Phone on the charger, alarm is set for tomorrow.")]),
    A("plugged-in-at-night", "Plugged in at night = sleep mode", "Plugging in between 22:00 and 03:00 silences notifications and sets media volume to zero.",
      ["sleep", "charging"], [charger("connected")],
      [dnd("alarms"), volume("media", 0), bright("manual", 5), log("Sleep mode on at {time}")], [window("22:00", "03:00")]),
    A("morning-unplug", "Good morning on unplug", "Unplugging between 06:00 and 10:00 turns DND off, restores volume and reads out the time and battery.",
      ["morning", "charging"], [charger("disconnected")],
      [dnd("off"), volume("ring", 70), volume("media", 50), bright("auto"), speak("Good morning. It is {time} and your battery is at {battery} percent.")],
      [window("06:00", "10:00")]),
    A("weekday-alarm-backup", "Weekday backup alarm", "Every weekday at 21:30 sets a 07:45 backup alarm in Samsung Clock (tap the notification to confirm).",
      ["sleep", "school"], [time("21:30", WEEKDAYS)], [alarm(7, 45, "Backup alarm")]),
    A("sunday-reset", "Sunday night reset", "Sunday 20:00 reminder to plan the week, charge earbuds and check Brightspace.",
      ["school", "planning"], [time("20:00", ["sun"])],
      [notify("Sunday reset", "Plan the week, charge earbuds, check Brightspace for due dates."), vibrate("double")]),
    A("no-doomscroll", "Late-night screen nudge", "If the screen turns on after midnight, nudges you to go to sleep.",
      ["sleep", "focus"], [screen("on")],
      [vibrate("short"), notify("It's {time}", "Tomorrow-you would like some sleep.")], [window("00:00", "05:00")]),

    # --- school & focus -------------------------------------------------------------------------
    A("campus-arrival", "Arrive on campus", "Joining eduroam on a weekday sets the phone to vibrate and logs your arrival.",
      ["school", "location"], [wifi(CAMPUS_WIFI, "connected")],
      [ringer("vibrate"), log("Arrived on campus at {time}")], [dow(WEEKDAYS)]),
    A("campus-leave", "Leave campus", "Leaving eduroam restores the normal ringer.",
      ["school", "location"], [wifi(CAMPUS_WIFI, "disconnected")], [ringer("normal")]),
    A("lecture-mode", "Lecture mode (tile 1)", "Quick-settings tile 1: vibrate, DND priority only, and a 50-minute timer.",
      ["school", "focus"], [tile(1)], [ringer("vibrate"), dnd("priority"), timer(3000, "Lecture"), notify("Lecture mode", "DND on for 50 minutes.")]),
    A("lecture-mode-off", "Lecture mode off (tile 2)", "Quick-settings tile 2: ends lecture mode.",
      ["school", "focus"], [tile(2)], [dnd("off"), ringer("normal"), notify("Lecture mode off", "Ringer back to normal.")]),
    A("pomodoro", "Pomodoro 25/5", "Manual: 25 minutes of DND, then a buzz and a 5-minute break timer.",
      ["focus"], [manual("Pomodoro")],
      [dnd("priority"), notify("Focus", "25 minutes. Phone down."), timer(1500, "Focus block")]),
    A("study-session", "Study session", "Manual: DND priority, media at 30% for lo-fi, opens Spotify.",
      ["focus", "music"], [manual("Study session")],
      [dnd("priority"), volume("media", 30), open_app(SPOTIFY)]),
    A("assignment-check", "Weekday assignment check", "Weekdays at 17:00, reminds you to check Brightspace and Notes for what is due.",
      ["school"], [time("17:00", WEEKDAYS)], [notify("Due soon?", "Check Brightspace and your Samsung Notes to-do list.")]),
    A("exam-morning", "Exam morning", "Manual: sets two alarms, max alarm volume and a calm reminder.",
      ["school"], [manual("Exam morning")],
      [volume("alarm", 100), alarm(6, 45, "Exam: wake up"), alarm(7, 0, "Exam: leave in 30"), speak("Good luck today. You prepared for this.")]),
    A("brightspace-alert", "Brightspace announcement buzz", "When the Brightspace Pulse app posts a notification, vibrates twice so it is not missed.",
      ["school", "notifications"], [notif("com.d2l.brightspace.student.android")], [vibrate("double")]),

    # --- driving & commuting --------------------------------------------------------------------
    A("car-connected", "In the car", "When a Bluetooth device named 'Car' connects, sets media volume to 70% and opens Google Maps (tap to open).",
      ["driving"], [bt("Car", "connected")],
      [volume("media", 70), open_app(MAPS), notify("Drive safe", "Maps is one tap away.")]),
    A("car-disconnected", "Parked", "When the car disconnects, logs the time so you remember when you parked.",
      ["driving"], [bt("Car", "disconnected")], [setvar("parked_at", "{time}"), notify("Parked", "Parked at {parked_at}.")]),
    A("driving-dnd", "Driving focus", "While the car is connected, DND priority so only favourites ring through.",
      ["driving", "focus"], [bt("Car", "connected")], [dnd("priority")]),
    A("driving-dnd-off", "Driving focus off", "Car disconnects: DND off.", ["driving", "focus"], [bt("Car", "disconnected")], [dnd("off")]),
    A("bus-timer", "Bus countdown", "Manual: 7-minute timer for the walk to the bus stop.", ["commute"], [manual("Bus timer")], [timer(420, "Leave for the bus")]),

    # --- audio & media --------------------------------------------------------------------------
    A("headphones-in", "Headphones in", "Plugging in or connecting headphones sets media to 40% and resumes music.",
      ["music"], [headset("connected")], [volume("media", 40), media("play")]),
    A("headphones-out", "Headphones out", "Disconnecting headphones pauses music so it does not blast from the speaker.",
      ["music"], [headset("disconnected")], [media("pause")]),
    A("gym-mode", "Gym mode (tile 3)", "Quick-settings tile 3: media 80%, ringer vibrate, opens Spotify.",
      ["fitness", "music"], [tile(3)], [volume("media", 80), ringer("vibrate"), open_app(SPOTIFY)]),
    A("skip-track", "Skip track", "Manual shortcut that skips to the next song.", ["music"], [manual("Next song")], [media("next")]),
    A("quiet-hours-volume", "Quiet-hours volume cap", "At 22:30 every day caps media volume at 25%.",
      ["sleep", "music"], [time("22:30")], [volume("media", 25)]),

    # --- battery & charging ---------------------------------------------------------------------
    A("battery-low-20", "Battery at 20%", "Below 20% while not charging: dims the screen and turns off auto-rotate.",
      ["battery"], [battery_level("below", 20)],
      [bright("manual", 25), rotate(False), notify("Battery {battery}%", "Dimmed the screen to stretch it.")], [charging(False)]),
    A("battery-critical-10", "Battery at 10%", "Below 10%: speaks a warning and opens the battery saver panel.",
      ["battery"], [battery_level("below", 10)],
      [speak("Battery at {battery} percent."), panel("battery_saver")], [charging(False)]),
    A("battery-full-unplug", "Unplug at 85%", "Charging past 85% reminds you to unplug to protect battery health.",
      ["battery", "charging"], [battery_level("above", 85)],
      [notify("Battery at {battery}%", "Unplug to keep the battery healthy."), vibrate("long")], [charging(True)]),
    A("charging-confirm", "Charging confirmation", "Short buzz and log entry whenever the charger connects.",
      ["charging"], [charger("connected")], [vibrate("short"), log("Charging started at {time}, battery {battery}%")]),
    A("restore-after-boot", "Restore after restart", "After a reboot, reapplies normal ringer and brightness, then confirms RoutineForge is running.",
      ["system"], [boot()], [ringer("normal"), bright("auto"), notify("RoutineForge", "Running again after restart.")]),

    # --- home -----------------------------------------------------------------------------------
    A("home-arrival", "Arrive home", "Joining home Wi-Fi turns the ringer to normal and media to 50%.",
      ["home", "location"], [wifi(HOME_WIFI, "connected")], [ringer("normal"), volume("media", 50), log("Home at {time}")]),
    A("leave-home", "Leave home check", "Leaving home Wi-Fi in the morning reminds you about keys, wallet and student card.",
      ["home", "location"], [wifi(HOME_WIFI, "disconnected")],
      [notify("Got everything?", "Keys, wallet, student card, charger.")], [window("06:00", "12:00")]),
    A("ha-arrive", "Home Assistant: arrived", "Joining home Wi-Fi calls a Home Assistant webhook (replace the URL with yours).",
      ["home", "smart-home"], [wifi(HOME_WIFI, "connected")],
      [hook("POST", "https://homeassistant.example.com/api/webhook/phone-home", '{"event":"arrived","battery":"{battery}"}')]),
    A("ntfy-low-battery", "Tell another device the phone is dying", "Below 15% sends a push through ntfy.sh (change the topic).",
      ["battery", "smart-home"], [battery_level("below", 15)],
      [hook("POST", "https://ntfy.sh/routineforge-change-me", "Phone battery at {battery}%")], [charging(False)]),

    # --- notifications & people -----------------------------------------------------------------
    A("whatsapp-urgent", "Urgent WhatsApp", "A WhatsApp notification containing 'urgent' is read aloud even in vibrate mode.",
      ["notifications"], [notif("com.whatsapp", "urgent")],
      [vibrate("long"), speak("Urgent message: {notification_title}. {notification_text}")]),
    A("discord-mention", "Discord mention log", "Logs Discord notifications that mention you, for later review.",
      ["notifications"], [notif("com.discord", "mentioned you")], [log("Discord: {notification_title} - {notification_text}")]),
    A("gmail-interview", "Interview email alert", "Gmail notification mentioning 'interview' buzzes and copies the subject to the clipboard.",
      ["notifications", "career"], [notif("com.google.android.gm", "interview")],
      [vibrate("double"), clip("{notification_title}"), notify("Interview email", "{notification_title}")]),
    A("delivery-alert", "Package delivery", "A notification containing 'delivered' from any app triggers a spoken heads-up.",
      ["notifications", "home"], [notif("", "delivered")], [speak("Heads up, a package was delivered.")]),

    # --- utilities ------------------------------------------------------------------------------
    A("torch-toggle", "Flashlight toggle", "Manual home-screen shortcut that toggles the flashlight.", ["utility"], [manual("Flashlight")], [torch("toggle")]),
    A("find-my-phone", "Find my phone", "Manual: max ring volume, ringer normal and a long buzz.",
      ["utility"], [manual("Find my phone")], [ringer("normal"), volume("ring", 100), vibrate("long"), speak("I am here.")]),
    A("quick-note", "Quick note", "Manual: opens Samsung Notes.", ["utility"], [manual("Quick note")], [open_app(NOTES)]),
    A("reading-mode", "Reading mode", "Manual: low brightness, auto-rotate off, DND priority.",
      ["focus"], [manual("Reading mode")], [bright("manual", 30), rotate(False), dnd("priority")]),
    A("video-mode", "Video in landscape", "Manual: auto-rotate on, media 60%, brightness auto.",
      ["media"], [manual("Video mode")], [rotate(True), volume("media", 60), bright("auto")]),
    A("wifi-panel", "Wi-Fi panel", "Manual: opens the Wi-Fi panel (Android does not let apps toggle Wi-Fi directly).",
      ["utility"], [manual("Wi-Fi")], [panel("wifi")]),
    A("hydrate", "Hydration reminder", "Every 90 minutes between 09:00 and 21:00, a gentle reminder to drink water.",
      ["health"], [interval(90)], [notify("Water", "Have a glass of water.")], [window("09:00", "21:00")]),
    A("stretch-break", "Stretch break", "Every hour on weekdays 10:00 to 18:00, a buzz to stand up.",
      ["health", "focus"], [interval(60)], [vibrate("double"), notify("Stand up", "Two minutes of stretching.")],
      [window("10:00", "18:00"), dow(WEEKDAYS)]),
    A("count-unlocks", "Count screen-ons", "Keeps a running log line each time the screen turns on during the day.",
      ["focus", "logging"], [screen("on")], [log("Screen on at {time}")], [window("08:00", "23:00")], enabled=False),

    # --- multi-step -----------------------------------------------------------------------------
    A("leave-the-house", "Leaving the house", "Manual: runs 'leave-home' checks and caps volume, then reads out battery.",
      ["home"], [manual("Leaving")], [run("leave-home"), volume("media", 40), speak("Battery is {battery} percent. Have a good one.")]),
    A("morning-briefing", "Morning briefing", "Manual: reads out the day, date, time and battery, then opens the Samsung Calendar.",
      ["morning"], [manual("Briefing")],
      [speak("It is {day}, {date}. The time is {time} and the battery is at {battery} percent."), open_app(CAL)]),
    A("meeting-start", "Meeting starting", "Manual: vibrate, DND priority, opens Teams, and a reminder after 10 minutes that DND is still on.",
      ["work", "focus"], [manual("Meeting")],
      [ringer("vibrate"), dnd("priority"), open_app("com.microsoft.teams"), wait(600), notify("Meeting", "DND stays on; tap Lecture mode off when done.")]),
]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    ids = [a["id"] for a in LIBRARY]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for a in LIBRARY:
        (OUT / f"{a['id']}.json").write_text(json.dumps(a, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    bundle = {"schema": "routineforge/bundle-v1", "name": "RoutineForge starter library", "automations": LIBRARY}
    (OUT.parent / "bundles").mkdir(exist_ok=True)
    (OUT.parent / "bundles" / "starter-library.json").write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(LIBRARY)} automations")


if __name__ == "__main__":
    main()
