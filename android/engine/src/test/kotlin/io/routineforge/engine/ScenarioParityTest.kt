package io.routineforge.engine

import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * ADR 0007: the Kotlin engine replays every resolved scenario written by the Python reference
 * engine (tools/build_scenarios.py) and must produce the identical trace, line for line.
 */
class ScenarioParityTest {
    private val headFmt = DateTimeFormatter.ofPattern("EEE HH:mm", Locale.ENGLISH)

    private fun event(o: JsonObject): Event {
        fun s(k: String) = o.getValue(k).jsonPrimitive.content
        fun b(k: String) = o.getValue(k).jsonPrimitive.boolean
        fun i(k: String) = o.getValue(k).jsonPrimitive.int
        return when (s("type")) {
            "time_fired" -> Event.TimeFired(s("automation_id"), i("trigger_index"))
            "interval_fired" -> Event.IntervalFired(s("automation_id"), i("trigger_index"))
            "charger" -> Event.Charger(b("connected"))
            "battery" -> Event.Battery(i("percent"))
            "boot" -> Event.Boot
            "screen" -> Event.Screen(b("on"))
            "headset" -> Event.Headset(b("connected"))
            "bluetooth" -> Event.Bluetooth(s("name"), b("connected"))
            "wifi" -> Event.Wifi(s("ssid"), b("connected"))
            "notification" -> Event.Notification(s("package"), s("title"), s("text"))
            "manual" -> Event.Manual(s("automation_id"))
            "tile" -> Event.Tile(i("slot"))
            else -> error("unknown event ${s("type")}")
        }
    }

    private fun fmtEvent(o: JsonObject): String =
        Engine.formatAction(Item(o.getValue("type").jsonPrimitive.content, o))

    private fun apply(state: FakeState, set: JsonObject) {
        for ((k, v) in set) when (k) {
            "battery" -> state.battery = v.jsonPrimitive.int
            "charging" -> state.charging = v.jsonPrimitive.boolean
            "ringer" -> state.ringer = v.jsonPrimitive.content
            "ssid" -> state.ssid = if (v is JsonNull) null else v.jsonPrimitive.content
            else -> error("unknown state key $k")
        }
    }

    private fun replay(file: File): Pair<List<String>, List<String>> = kotlinx.coroutines.runBlocking {
        val fx = Json.parseToJsonElement(file.readText()).jsonObject
        val autos = fx.getValue("library").jsonArray.map {
            Automation.from(Json.parseToJsonElement(File("../../library/${it.jsonPrimitive.content}.json").readText()).jsonObject)
        } + fx.getValue("automations").jsonArray.map { Automation.from(it.jsonObject) }
        val state = FakeState(now = LocalDateTime.parse(fx.getValue("start").jsonPrimitive.content), battery = 80, ssid = null)
        apply(state, fx.getValue("state").jsonObject)
        val engine = Engine(state, RecordingPlatform(), MemoryVariables(), {}, {}).apply { automations = autos }
        val trace = mutableListOf<String>()
        for (step in fx.getValue("steps").jsonArray.map { it.jsonObject }) {
            state.now = LocalDateTime.parse(step.getValue("at").jsonPrimitive.content)
            apply(state, step.getValue("set").jsonObject)
            val ev = step.getValue("event") as? JsonObject ?: continue
            for (r in engine.dispatch(event(ev))) {
                val head = "${state.now.format(headFmt)} ${fmtEvent(ev)} -> ${r.automationId}"
                trace += if (r.ran) "$head ran [${r.trace.joinToString("; ")}]" else "$head skipped (${r.reason})"
            }
        }
        trace to fx.getValue("trace").jsonArray.map { it.jsonPrimitive.content }
    }

    @Test fun everyScenarioMatchesPython() {
        val files = File("../../tests/fixtures/scenarios").listFiles { f -> f.extension == "json" }!!.sorted()
        assertTrue(files.size >= 3)
        for (f in files) {
            val (got, want) = replay(f)
            assertEquals("${f.name} line count", want.size, got.size)
            want.zip(got).forEachIndexed { i, (w, g) -> assertEquals("${f.name} line $i", w, g) }
        }
    }
}
