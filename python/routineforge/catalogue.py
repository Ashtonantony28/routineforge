"""The RoutineForge v1 catalogue: every trigger, condition and action the phone runtime supports.

This module is the single source of truth (ADR 0002). The JSON Schema in ``schema/`` and
``schema/catalogue.json`` (read by the Kotlin engine's tests) are generated from it with
``rf schema --write``; a test fails if the committed files drift from this module.

Each item lists its fields in order. Every field is required (ADR 0003): a spec never relies on a
runtime default, so what Claude writes is exactly what runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_ID = "routineforge/v1"
BUNDLE_ID = "routineforge/bundle-v1"

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# Permission keys understood by the app's permission checklist (android/app/.../Permissions.kt).
PERMISSIONS = {
    "post_notifications": "Show notifications (Android 13+ runtime permission)",
    "dnd_access": "Do Not Disturb access (changing DND or silent mode)",
    "write_settings": "Modify system settings (brightness, auto-rotate)",
    "notification_listener": "Notification access (read incoming notifications)",
    "exact_alarm": "Alarms & reminders (exact time triggers)",
    "bluetooth_connect": "Nearby devices (Bluetooth device names)",
    "location": "Precise location, allowed all the time (Android only reveals Wi-Fi names with it)",
}


@dataclass(frozen=True)
class Field:
    name: str
    kind: str  # str | int | bool | enum | days | time | url | package | slug
    doc: str
    enum: tuple[str, ...] = ()
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True)
class Item:
    type: str
    doc: str
    fields: tuple[Field, ...] = ()
    permissions: tuple[str, ...] = ()
    opens_ui: bool = False  # starts an activity; Android blocks that from the background
    background: bool = True  # trigger only: fires without the user looking at the phone


def F(name: str, kind: str, doc: str, **kw) -> Field:  # noqa: N802 - terse table syntax
    if "enum" in kw:
        kw["enum"] = tuple(kw["enum"])
    return Field(name, kind, doc, **kw)


ON_OFF = ("connected", "disconnected")

TRIGGERS: tuple[Item, ...] = (
    Item("time", "At a time of day on the chosen days.",
         (F("at", "time", "24-hour local time, HH:MM"), F("days", "days", "Days it fires on")),
         ("exact_alarm",)),
    Item("interval", "Every N minutes (Android's floor is 15).",
         (F("minutes", "int", "Period in minutes", min=15, max=1440),)),
    Item("charger", "Charger plugged in or unplugged.",
         (F("state", "enum", "Edge that fires", enum=ON_OFF),)),
    Item("battery_level", "Battery level crosses a threshold.",
         (F("direction", "enum", "Fires when it drops below or rises above", enum=("below", "above")),
          F("percent", "int", "Threshold", min=1, max=100))),
    Item("boot", "Phone finished starting up."),
    Item("screen", "Screen turned on or off.",
         (F("state", "enum", "Edge that fires", enum=("on", "off")),)),
    Item("headset", "Wired or Bluetooth headset connected or disconnected.",
         (F("state", "enum", "Edge that fires", enum=ON_OFF),)),
    Item("bluetooth_device", "A Bluetooth device connects or disconnects.",
         (F("name", "str", "Device name as shown in Bluetooth settings; empty = any device"),
          F("state", "enum", "Edge that fires", enum=ON_OFF)),
         ("bluetooth_connect",)),
    Item("wifi", "Joins or leaves a Wi-Fi network.",
         (F("ssid", "str", "Network name; empty = any network"),
          F("state", "enum", "Edge that fires", enum=ON_OFF)),
         ("location",)),
    Item("notification", "A notification arrives from an app.",
         (F("package", "package", "App package, e.g. com.whatsapp; empty = any app"),
          F("text_contains", "str", "Case-insensitive text the title or body must contain; empty = any")),
         ("notification_listener",)),
    Item("manual", "Run from the app, a home-screen shortcut or a share link.",
         (F("label", "str", "Button/shortcut label"),), background=False),
    Item("tile", "Tap a RoutineForge quick-settings tile (slots 1-3).",
         (F("slot", "int", "Tile slot", min=1, max=3),), background=False),
)

CONDITIONS: tuple[Item, ...] = (
    Item("time_window", "Current time is inside a window (may wrap past midnight).",
         (F("start", "time", "HH:MM"), F("end", "time", "HH:MM"))),
    Item("day_of_week", "Today is one of these days.", (F("days", "days", "Allowed days"),)),
    Item("battery", "Battery is below or above a level.",
         (F("op", "enum", "Comparison", enum=("below", "above")),
          F("percent", "int", "Level", min=1, max=100))),
    Item("charging", "Phone is or is not charging.", (F("is", "bool", "Required charging state"),)),
    Item("ringer_mode", "Ringer is in this mode.",
         (F("mode", "enum", "Ringer mode", enum=("normal", "vibrate", "silent")),)),
    Item("wifi_ssid", "Connected (or not) to a named Wi-Fi network.",
         (F("ssid", "str", "Network name"), F("connected", "bool", "Required state")),
         ("location",)),
)

ACTIONS: tuple[Item, ...] = (
    Item("notify", "Post a notification.",
         (F("title", "str", "Title"), F("text", "str", "Body")), ("post_notifications",)),
    Item("speak", "Read text aloud with text-to-speech.", (F("text", "str", "Text to speak"),)),
    Item("vibrate", "Vibrate.", (F("pattern", "enum", "Pattern", enum=("short", "long", "double")),)),
    Item("flashlight", "Torch on, off or toggle.",
         (F("state", "enum", "Torch state", enum=("on", "off", "toggle")),)),
    Item("ringer_mode", "Set ringer mode.",
         (F("mode", "enum", "Mode", enum=("normal", "vibrate", "silent")),), ("dnd_access",)),
    Item("dnd", "Set Do Not Disturb.",
         (F("mode", "enum", "Filter", enum=("off", "priority", "alarms", "total_silence")),),
         ("dnd_access",)),
    Item("volume", "Set a volume stream to a percentage.",
         (F("stream", "enum", "Stream", enum=("media", "ring", "notification", "alarm")),
          F("percent", "int", "Level", min=0, max=100)), ("dnd_access",)),
    Item("brightness", "Set screen brightness.",
         (F("mode", "enum", "auto uses adaptive brightness; manual uses percent",
            enum=("auto", "manual")),
          F("percent", "int", "Level for manual mode", min=0, max=100)), ("write_settings",)),
    Item("auto_rotate", "Turn auto-rotate on or off.",
         (F("enabled", "bool", "Auto-rotate"),), ("write_settings",)),
    Item("open_app", "Open an app.", (F("package", "package", "App package"),), opens_ui=True),
    Item("open_url", "Open a web page.", (F("url", "url", "https:// URL"),), opens_ui=True),
    Item("open_settings", "Open a settings panel (Android does not let apps flip these directly).",
         (F("panel", "enum", "Panel",
            enum=("wifi", "internet", "bluetooth", "nfc", "volume", "battery_saver", "location")),),
         opens_ui=True),
    Item("set_alarm", "Create an alarm in the Clock app.",
         (F("hour", "int", "Hour 0-23", min=0, max=23), F("minute", "int", "Minute", min=0, max=59),
          F("label", "str", "Alarm label")), opens_ui=True),
    Item("set_timer", "Start a timer in the Clock app.",
         (F("seconds", "int", "Length", min=1, max=86400), F("label", "str", "Timer label")),
         opens_ui=True),
    Item("clipboard", "Copy text to the clipboard.", (F("text", "str", "Text"),)),
    Item("webhook", "Send an HTTPS request (IFTTT, Home Assistant, ntfy...).",
         (F("method", "enum", "Method", enum=("GET", "POST")), F("url", "url", "https:// URL"),
          F("body", "str", "Request body for POST (JSON or text); empty for GET"))),
    Item("media", "Media control.",
         (F("command", "enum", "Key", enum=("play_pause", "play", "pause", "next", "previous")),)),
    Item("set_variable", "Store a value for later {placeholders}.",
         (F("name", "slug", "Variable name"), F("value", "str", "Value (placeholders allowed)"))),
    Item("wait", "Pause before the next action.", (F("seconds", "int", "Delay", min=1, max=600),)),
    Item("run_automation", "Run another automation by id (skipping its triggers).",
         (F("id", "slug", "Automation id"),)),
    Item("log", "Write a line to the RoutineForge activity log.", (F("message", "str", "Text"),)),
)

# Placeholders always available in text fields, besides variables set with set_variable.
BUILTIN_PLACEHOLDERS = (
    "time", "date", "day", "battery", "charging", "ssid",
    "notification_app", "notification_title", "notification_text", "device_name",
)

SECTIONS = {"triggers": TRIGGERS, "conditions": CONDITIONS, "actions": ACTIONS}


def item(section: str, type_: str) -> Item:
    for it in SECTIONS[section]:
        if it.type == type_:
            return it
    raise KeyError(f"{section}.{type_}")

# Plain-English phrase per item, rendered by ``routineforge.explain`` and its Kotlin twin
# (``Explain.kt``). Mini-language: ``{f}`` formats field f by its kind; ``{f:02}`` zero-pads an
# int; ``{f:dur}`` formats seconds as "1 h 30 min"; ``{f?A|B}`` picks A when f is truthy (true,
# non-empty, non-zero) else B; ``{f=v?A|B}`` picks A when f equals v. A and B may nest.
SAY: dict[str, dict[str, str]] = {
    "triggers": {
        "time": "it's {at} {days}",
        "interval": "another {minutes} minutes pass",
        "charger": "the charger is {state}",
        "battery_level": "the battery {direction=below?drops below|rises above} {percent}%",
        "boot": "the phone starts up",
        "screen": "the screen turns {state}",
        "headset": "a headset is {state}",
        "bluetooth_device": "{name?{name}|any Bluetooth device} {state=connected?connects|disconnects}",
        "wifi": "the phone {state=connected?joins|leaves} {ssid?{ssid}|any Wi-Fi network}",
        "notification": "a notification arrives from {package?{package}|any app}"
                        "{text_contains? containing {text_contains}|}",
        "manual": "you tap {label}",
        "tile": "you tap quick-settings tile {slot}",
    },
    "conditions": {
        "time_window": "it's between {start} and {end}",
        "day_of_week": "it's {days}",
        "battery": "the battery is {op} {percent}%",
        "charging": "the phone is {is?charging|not charging}",
        "ringer_mode": "the ringer is on {mode}",
        "wifi_ssid": "the phone is {connected?connected|not connected} to {ssid}",
    },
    "actions": {
        "notify": "show a notification {title}",
        "speak": "say {text}",
        "vibrate": "vibrate ({pattern})",
        "flashlight": "{state=toggle?toggle the flashlight|turn the flashlight {state}}",
        "ringer_mode": "set the ringer to {mode}",
        "dnd": "{mode=off?turn Do Not Disturb off|turn Do Not Disturb on ({mode})}",
        "volume": "set {stream} volume to {percent}%",
        "brightness": "{mode=auto?switch to adaptive brightness|set brightness to {percent}%}",
        "auto_rotate": "turn auto-rotate {enabled?on|off}",
        "open_app": "open {package}",
        "open_url": "open {url}",
        "open_settings": "open the {panel} settings",
        "set_alarm": "set an alarm for {hour:02}:{minute:02}{label? called {label}|}",
        "set_timer": "start a {seconds:dur} timer{label? called {label}|}",
        "clipboard": "copy {text} to the clipboard",
        "webhook": "send a {method} request to {url}",
        "media": "press media {command}",
        "set_variable": "set {name} to {value}",
        "wait": "wait {seconds:dur}",
        "run_automation": "run {id}",
        "log": "log {message}",
    },
}
