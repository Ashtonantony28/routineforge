package io.routineforge.engine

import org.junit.Assert.assertEquals
import org.junit.Test

class CatalogueTest {
    @Test fun counts() {
        val c = Catalogue.default
        assertEquals(listOf(12, 6, 21), listOf("triggers", "conditions", "actions").map { c.sections.getValue(it).size })
        assertEquals("routineforge/v1", c.schemaId)
    }
}
