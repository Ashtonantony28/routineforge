package io.routineforge.engine

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

class PackTest {
    @Test fun decodesWhatPythonEncoded() {
        val golden = Json.parseToJsonElement(javaClass.getResourceAsStream("/pack-golden.json")!!.bufferedReader().readText()).jsonObject
        assertEquals(golden.getValue("json").jsonPrimitive.content, Pack.decode(golden.getValue("payload").jsonPrimitive.content))
    }

    @Test fun roundTrip() {
        val json = """{"a":"héllo","b":[1,2,3]}"""
        assertEquals(json, Pack.decode(Pack.encode(json)))
    }

    @Test fun payloadFromAllLinkForms() {
        assertEquals("abc", Pack.payloadFrom("routineforge://import?d=abc"))
        assertEquals("abc", Pack.payloadFrom("https://ashtonantony28.github.io/routineforge/i/#abc"))
        assertEquals("abc", Pack.payloadFrom("abc"))
    }
}
