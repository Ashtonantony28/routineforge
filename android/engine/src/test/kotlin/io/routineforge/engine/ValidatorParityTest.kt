package io.routineforge.engine

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Golden-model check (ADR 0004): Kotlin reports exactly the codes Python does on every fixture. */
class ValidatorParityTest {
    private val validator = Validator()
    private fun resource(path: String) = javaClass.getResourceAsStream("/$path")!!.bufferedReader().readText()

    @Test fun everyFixtureMatchesPython() {
        val expected = Json.parseToJsonElement(resource("expected.json")).jsonObject
        assertTrue(expected.size >= 28)
        val mismatches = expected.mapNotNull { (rel, codes) ->
            val want = codes.jsonArray.map { it.jsonPrimitive.content }
            val got = validator.validate(resource(rel))
            if (got.codes != want) "$rel: want $want got ${got.codes} ${got.issues}" else null
        }
        assertEquals(emptyList<String>(), mismatches)
    }

    @Test fun okMatchesFolder() {
        val expected = Json.parseToJsonElement(resource("expected.json")).jsonObject
        for (rel in expected.keys) assertEquals(rel, rel.startsWith("valid/"), validator.validate(resource(rel)).ok)
    }

    @Test fun wholeStarterLibraryIsValid() {
        val files = File("../../library").listFiles { f -> f.extension == "json" }!!.sorted()
        assertTrue(files.size >= 50)
        for (f in files) assertTrue("${f.name}: ${validator.validate(f.readText()).issues}", validator.validate(f.readText()).ok)
        assertTrue(validator.validate(File("../../bundles/starter-library.json").readText()).ok)
    }

    @Test fun permissionsCollected() {
        val r = validator.validate(File("../../library/bedtime-wind-down.json").readText())
        assertEquals(setOf("exact_alarm", "write_settings", "dnd_access", "post_notifications"), r.permissions)
    }

    @Test fun garbageIsRejectedNotThrown() {
        assertEquals(listOf("E001"), validator.validate("{not json").codes)
        assertEquals(listOf("E001"), validator.validate("[1,2]").codes)
    }
}
