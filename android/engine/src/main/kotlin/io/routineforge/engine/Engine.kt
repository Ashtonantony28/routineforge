package io.routineforge.engine

import kotlinx.coroutines.delay
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import java.util.Locale

/** Things that can fire a trigger. The app's receivers translate Android broadcasts into these. */
sealed interface Event {
    data class TimeFired(val automationId: String, val triggerIndex: Int) : Event
    data class IntervalFired(val automationId: String, val triggerIndex: Int) : Event
    data class Charger(val connected: Boolean) : Event
    data class Battery(val percent: Int) : Event
    data object Boot : Event
    data class Screen(val on: Boolean) : Event
    data class Headset(val connected: Boolean) : Event
    data class Bluetooth(val name: String, val connected: Boolean) : Event
    data class Wifi(val ssid: String, val connected: Boolean) : Event
    data class Notification(val pkg: String, val title: String, val text: String) : Event
    data class Manual(val automationId: String) : Event
    data class Tile(val slot: Int) : Event
}

/** Read-only phone state for conditions and placeholders. */
interface DeviceState {
    fun now(): LocalDateTime
    fun battery(): Int
    fun charging(): Boolean
    fun ringerMode(): String  // normal | vibrate | silent
    fun ssid(): String?       // null when not on Wi-Fi or the name is hidden
    fun deviceName(): String
}

interface VariableStore {
    fun get(name: String): String?
    fun set(name: String, value: String)
}

class MemoryVariables : VariableStore {
    private val map = mutableMapOf<String, String>()
    override fun get(name: String) = map[name]
    override fun set(name: String, value: String) { map[name] = value }
}

data class RunContext(val automation: Automation, val event: Event, val userInitiated: Boolean)

sealed interface Outcome {
    data object Done : Outcome
    data class Skipped(val reason: String) : Outcome
    data class Failed(val reason: String) : Outcome
}

/** Performs the actions that touch Android (everything except wait/set_variable/run_automation/log). */
interface Platform {
    val supported: Set<String>
    suspend fun perform(action: Item, ctx: RunContext): Outcome
}

data class RunRecord(
    val automationId: String, val event: Event, val ran: Boolean, val reason: String,
    val outcomes: List<Pair<String, Outcome>>,
    /** Canonical action lines, identical to routineforge.engine.fmt_action (ADR 0007 parity). */
    val trace: List<String> = emptyList(),
)

/**
 * The automation engine: match an event against triggers, check conditions, run actions in order.
 * Pure Kotlin so it is fully unit-tested on the JVM (the cloud has no emulator).
 */
class Engine(
    private val state: DeviceState,
    private val platform: Platform,
    private val variables: VariableStore = MemoryVariables(),
    private val log: (String) -> Unit = {},
    private val sleep: suspend (Long) -> Unit = { delay(it) },
) {
    @Volatile var automations: List<Automation> = emptyList()
    private var lastBattery: Int? = null

    private val placeholderRe = Regex("\\{([a-z0-9_]+)\\}")

    val engineActions = setOf("wait", "set_variable", "run_automation", "log")

    /** Dispatch an event; returns one record per automation whose trigger matched. */
    suspend fun dispatch(event: Event): List<RunRecord> {
        val prevBattery = lastBattery
        if (event is Event.Battery) lastBattery = event.percent
        val records = mutableListOf<RunRecord>()
        for (a in automations) {
            if (!a.enabled) continue
            if (a.triggers.withIndex().none { (i, t) -> matches(a, i, t, event, prevBattery) }) continue
            records += run(a, event, userInitiated = event is Event.Manual || event is Event.Tile, depth = 0)
        }
        return records
    }

    /** Run an automation's actions directly (manual button, shortcut, run_automation). */
    suspend fun runNow(id: String): RunRecord? = automations.find { it.id == id }?.let { run(it, Event.Manual(id), true, 0) }

    fun matches(a: Automation, index: Int, t: Item, e: Event, prevBattery: Int?): Boolean = when (t.type) {
        "time" -> e is Event.TimeFired && e.automationId == a.id && e.triggerIndex == index
        "interval" -> e is Event.IntervalFired && e.automationId == a.id && e.triggerIndex == index
        "charger" -> e is Event.Charger && e.connected == (t.str("state") == "connected")
        "battery_level" -> e is Event.Battery && prevBattery != null && t.int("percent").let { p ->
            if (t.str("direction") == "below") prevBattery >= p && e.percent < p else prevBattery <= p && e.percent > p
        }
        "boot" -> e is Event.Boot
        "screen" -> e is Event.Screen && e.on == (t.str("state") == "on")
        "headset" -> e is Event.Headset && e.connected == (t.str("state") == "connected")
        "bluetooth_device" -> e is Event.Bluetooth && e.connected == (t.str("state") == "connected") &&
            (t.str("name").isEmpty() || t.str("name").equals(e.name, ignoreCase = true))
        "wifi" -> e is Event.Wifi && e.connected == (t.str("state") == "connected") &&
            (t.str("ssid").isEmpty() || t.str("ssid") == e.ssid)
        "notification" -> e is Event.Notification && e.pkg != Validator.OWN_PACKAGE &&
            (t.str("package").isEmpty() || t.str("package") == e.pkg) &&
            (t.str("text_contains").isEmpty() || "${e.title}\n${e.text}".contains(t.str("text_contains"), ignoreCase = true))
        "manual" -> e is Event.Manual && e.automationId == a.id
        "tile" -> e is Event.Tile && e.slot == t.int("slot")
        else -> false
    }

    fun conditionHolds(c: Item): Boolean = when (c.type) {
        "time_window" -> Time.inWindow(state.now().format(HHMM), c.str("start"), c.str("end"))
        "day_of_week" -> Time.code(state.now().dayOfWeek) in c.list("days")
        "battery" -> if (c.str("op") == "below") state.battery() < c.int("percent") else state.battery() > c.int("percent")
        "charging" -> state.charging() == c.bool("is")
        "ringer_mode" -> state.ringerMode() == c.str("mode")
        "wifi_ssid" -> (state.ssid() == c.str("ssid")) == c.bool("connected")
        else -> false
    }

    private suspend fun run(a: Automation, event: Event, userInitiated: Boolean, depth: Int): RunRecord {
        val failed = a.conditions.firstOrNull { !conditionHolds(it) }
        if (failed != null) return RunRecord(a.id, event, false, "condition ${failed.type} not met", emptyList())
        val ctx = RunContext(a, event, userInitiated)
        val outcomes = mutableListOf<Pair<String, Outcome>>()
        val trace = mutableListOf<String>()
        for (raw in a.actions) {
            val x = expand(raw, event)
            val outcome = try {
                when (x.type) {
                    "wait" -> { sleep(x.int("seconds") * 1000L); Outcome.Done }
                    "set_variable" -> { variables.set(x.str("name"), x.str("value")); Outcome.Done }
                    "log" -> { log("[${a.id}] ${x.str("message")}"); Outcome.Done }
                    "run_automation" -> {
                        val target = automations.find { it.id == x.str("id") }
                        when {
                            target == null -> Outcome.Failed("no automation ${x.str("id")}")
                            depth >= MAX_DEPTH -> Outcome.Failed("run_automation nested deeper than $MAX_DEPTH")
                            else -> run(target, event, userInitiated, depth + 1).let { sub ->
                                trace += sub.trace.map { "${target.id}>$it" }
                                if (sub.ran) Outcome.Done else Outcome.Skipped(sub.reason)
                            }
                        }
                    }
                    else -> platform.perform(x, ctx)
                }
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                Outcome.Failed(e.message ?: e.javaClass.simpleName)
            }
            outcomes += x.type to outcome
            trace += formatAction(x)
            if (outcome is Outcome.Failed) log("[${a.id}] ${x.type} failed: ${outcome.reason}")
        }
        return RunRecord(a.id, event, true, "ran", outcomes, trace)
    }

    /** Replace {placeholders} in every string field (type excluded). Unknown names stay as written. */
    fun expand(item: Item, event: Event): Item {
        val values = builtins(event)
        val fields = JsonObject(item.fields.mapValues { (k, v) ->
            if (k != "type" && v is JsonPrimitive && v.isString)
                JsonPrimitive(placeholderRe.replace(v.content) { m -> values[m.groupValues[1]] ?: variables.get(m.groupValues[1]) ?: m.value })
            else v
        })
        return Item(item.type, fields)
    }

    private fun builtins(event: Event): Map<String, String> {
        val now = state.now()
        val n = event as? Event.Notification
        return mapOf(
            "time" to now.format(HHMM),
            "date" to now.toLocalDate().toString(),
            "day" to now.dayOfWeek.getDisplayName(TextStyle.FULL, Locale.ENGLISH),
            "battery" to state.battery().toString(),
            "charging" to if (state.charging()) "yes" else "no",
            "ssid" to (state.ssid() ?: ""),
            "notification_app" to (n?.pkg ?: ""),
            "notification_title" to (n?.title ?: ""),
            "notification_text" to (n?.text ?: ""),
            "device_name" to state.deviceName(),
        )
    }

    companion object {
        const val MAX_DEPTH = 4

        private fun fmt(v: kotlinx.serialization.json.JsonElement): String = when (v) {
            is kotlinx.serialization.json.JsonArray -> v.joinToString("|") { fmt(it) }
            is JsonPrimitive -> v.content
            else -> v.toString()
        }

        /** `type(k=v,k=v)` in field order; lists joined with `|`. */
        fun formatAction(i: Item): String =
            i.type + "(" + i.fields.entries.filter { it.key != "type" }.joinToString(",") { "${it.key}=${fmt(it.value)}" } + ")"
        val HHMM: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
    }
}
