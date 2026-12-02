package io.routineforge.engine

import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalDateTime

class FakeState(var now: LocalDateTime = LocalDateTime.of(2026, 12, 2, 23, 15), var battery: Int = 50,
                var charging: Boolean = false, var ringer: String = "normal", var ssid: String? = null) : DeviceState {
    override fun now() = now
    override fun battery() = battery
    override fun charging() = charging
    override fun ringerMode() = ringer
    override fun ssid() = ssid
    override fun deviceName() = "Galaxy S26"
}

class RecordingPlatform : Platform {
    val performed = mutableListOf<Item>()
    override val supported = Catalogue.default.sections.getValue("actions").keys
    override suspend fun perform(action: Item, ctx: RunContext): Outcome { performed += action; return Outcome.Done }
}

class EngineTest {
    private val validator = Validator()
    private fun lib(id: String) = Automation.from(Json.parseToJsonElement(File("../../library/$id.json").readText()).jsonObject)
    private fun auto(json: String): Automation {
        val r = validator.validate(json); assertTrue(r.issues.toString(), r.ok)
        return Automation.from(Json.parseToJsonElement(json).jsonObject)
    }

    private fun engine(state: FakeState = FakeState(), platform: RecordingPlatform = RecordingPlatform(),
                       logs: MutableList<String> = mutableListOf(), sleeps: MutableList<Long> = mutableListOf()) =
        Engine(state, platform, MemoryVariables(), { logs += it }, { sleeps += it })

    @Test fun pluggedInAtNightRunsOnlyInsideWindow() = runTest {
        val state = FakeState(now = LocalDateTime.of(2026, 12, 2, 23, 15))
        val p = RecordingPlatform()
        val logs = mutableListOf<String>()
        val e = engine(state, p, logs).apply { automations = listOf(lib("plugged-in-at-night")) }
        val r = e.dispatch(Event.Charger(true))
        assertTrue(r.single().ran)
        assertEquals(listOf("dnd", "volume", "brightness"), p.performed.map { it.type })
        assertEquals(listOf("[plugged-in-at-night] Sleep mode on at 23:15"), logs)

        state.now = LocalDateTime.of(2026, 12, 2, 14, 0)
        assertFalse(e.dispatch(Event.Charger(true)).single().ran)
        assertTrue(e.dispatch(Event.Charger(false)).isEmpty())
    }

    @Test fun batteryFiresOnlyOnCrossing() = runTest {
        val p = RecordingPlatform()
        val e = engine(platform = p).apply { automations = listOf(lib("battery-low-20")) }
        assertTrue(e.dispatch(Event.Battery(25)).isEmpty())   // first reading: no previous level
        assertTrue(e.dispatch(Event.Battery(21)).isEmpty())
        assertEquals(1, e.dispatch(Event.Battery(19)).size)  // crossed 20
        assertTrue(e.dispatch(Event.Battery(18)).isEmpty())   // already below
    }

    @Test fun notificationMatchAndPlaceholders() = runTest {
        val p = RecordingPlatform()
        val e = engine(platform = p).apply { automations = listOf(lib("whatsapp-urgent")) }
        assertTrue(e.dispatch(Event.Notification("com.whatsapp", "Mom", "nothing important")).isEmpty())
        e.dispatch(Event.Notification("com.whatsapp", "Mom", "URGENT call me"))
        assertEquals("Urgent message: Mom. URGENT call me", p.performed.last().str("text"))
        assertTrue(e.dispatch(Event.Notification("com.discord", "x", "urgent")).isEmpty())
    }

    @Test fun ownNotificationsNeverTrigger() = runTest {
        val e = engine().apply { automations = listOf(lib("delivery-alert")) }
        assertTrue(e.dispatch(Event.Notification(Validator.OWN_PACKAGE, "delivered", "")).isEmpty())
        assertEquals(1, e.dispatch(Event.Notification("com.amazon", "Delivered", "")).size)
    }

    @Test fun variablesWaitAndRunAutomation() = runTest {
        val p = RecordingPlatform(); val sleeps = mutableListOf<Long>()
        val a = auto("""{"schema":"routineforge/v1","id":"a","name":"A","description":"d","enabled":true,"tags":[],
            "triggers":[{"type":"manual","label":"A"}],"conditions":[],
            "actions":[{"type":"set_variable","name":"who","value":"{device_name}"},{"type":"wait","seconds":3},{"type":"run_automation","id":"b"}]}""")
        val b = auto("""{"schema":"routineforge/v1","id":"b","name":"B","description":"d","enabled":true,"tags":[],
            "triggers":[{"type":"manual","label":"B"}],"conditions":[],"actions":[{"type":"notify","title":"Hi {who}","text":"{battery}%"}]}""")
        val e = engine(platform = p, sleeps = sleeps).apply { automations = listOf(a, b) }
        val r = e.dispatch(Event.Manual("a")).single()
        assertEquals(listOf(3000L), sleeps)
        assertEquals("Hi Galaxy S26", p.performed.single().str("title"))
        assertEquals("50%", p.performed.single().str("text"))
        assertTrue(r.outcomes.all { it.second == Outcome.Done })
    }

    @Test fun runAutomationDepthIsCapped() = runTest {
        // x -> y -> x ... is legal per-file (no self call) but must not recurse forever.
        val x = auto("""{"schema":"routineforge/v1","id":"x","name":"X","description":"d","enabled":true,"tags":[],"triggers":[{"type":"manual","label":"X"}],"conditions":[],"actions":[{"type":"run_automation","id":"y"}]}""")
        val y = auto("""{"schema":"routineforge/v1","id":"y","name":"Y","description":"d","enabled":true,"tags":[],"triggers":[{"type":"manual","label":"Y"}],"conditions":[],"actions":[{"type":"run_automation","id":"x"}]}""")
        val logs = mutableListOf<String>()
        val e = engine(logs = logs).apply { automations = listOf(x, y) }
        e.dispatch(Event.Manual("x"))
        assertTrue(logs.any { "nested deeper" in it })
    }

    @Test fun disabledAutomationsAreSkipped() = runTest {
        val e = engine().apply { automations = listOf(lib("count-unlocks")) }
        assertTrue(e.dispatch(Event.Screen(true)).isEmpty())
    }

    @Test fun timeAndTileEventsTargetTheirAutomation() = runTest {
        val e = engine().apply { automations = listOf(lib("bedtime-wind-down"), lib("lecture-mode"), lib("lecture-mode-off")) }
        assertEquals(listOf("bedtime-wind-down"), e.dispatch(Event.TimeFired("bedtime-wind-down", 0)).map { it.automationId })
        assertEquals(listOf("lecture-mode"), e.dispatch(Event.Tile(1)).map { it.automationId })
        assertTrue(e.dispatch(Event.TimeFired("bedtime-wind-down", 1)).isEmpty())
    }

    @Test fun bluetoothNameIsCaseInsensitiveAndEmptyMeansAny() = runTest {
        val e = engine().apply { automations = listOf(lib("car-connected")) }
        assertEquals(1, e.dispatch(Event.Bluetooth("CAR", true)).size)
        assertTrue(e.dispatch(Event.Bluetooth("Buds3 Pro", true)).isEmpty())
    }

    @Test fun platformFailureIsRecordedAndLaterActionsStillRun() = runTest {
        val logs = mutableListOf<String>()
        val failing = object : Platform {
            override val supported = emptySet<String>()
            val done = mutableListOf<String>()
            override suspend fun perform(action: Item, ctx: RunContext): Outcome =
                if (action.type == "dnd") Outcome.Failed("no DND access") else Outcome.Done
        }
        val e = Engine(FakeState(), failing, MemoryVariables(), { logs += it }, {}).apply { automations = listOf(lib("plugged-in-at-night")) }
        val r = e.dispatch(Event.Charger(true)).single()
        assertEquals(4, r.outcomes.size)
        assertTrue(logs.any { "dnd failed: no DND access" in it })
    }
}
