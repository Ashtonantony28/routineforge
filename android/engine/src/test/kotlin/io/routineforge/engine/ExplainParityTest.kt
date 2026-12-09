package io.routineforge.engine

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Kotlin renders exactly the plain-English text Python pinned in explain-golden.json. */
class ExplainParityTest {
    @Test fun matchesPythonGolden() {
        val text = javaClass.getResourceAsStream("/explain-golden.json")!!.bufferedReader().readText()
        val cases = Json.parseToJsonElement(text).jsonArray
        assertTrue(cases.size >= 60)
        val explain = Explain()
        val mismatches = cases.mapNotNull { c ->
            val o = c.jsonObject
            val want = o.getValue("text").jsonPrimitive.content
            val got = explain.explain(Automation.from(o.getValue("automation").jsonObject))
            if (got != want) "want: $want\n got: $got" else null
        }
        assertEquals(emptyList<String>(), mismatches)
    }
}
