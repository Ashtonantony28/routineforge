package io.routineforge

import io.routineforge.engine.Catalogue
import org.junit.Assert.assertEquals
import org.junit.Test

/** Every catalogue action has exactly one implementation: in the engine or in AndroidPlatform. */
class CatalogueCoverageTest {
    @Test fun everyActionIsImplemented() {
        val catalogue = Catalogue.default.sections.getValue("actions").keys
        val engine = setOf("wait", "set_variable", "run_automation", "log")
        assertEquals(catalogue, AndroidPlatform.SUPPORTED + engine)
        assertEquals(emptySet<String>(), AndroidPlatform.SUPPORTED intersect engine)
    }

    @Test fun permissionKeysMatchCatalogue() {
        val keys = Permissions.entries.map { it.key }.toSet() - "battery_unrestricted"
        assertEquals(Catalogue.default.permissions.keys, keys)
    }

    @Test fun ssidCleaning() {
        assertEquals("eduroam", AndroidState.cleanSsid("\"eduroam\""))
        assertEquals(null, AndroidState.cleanSsid("<unknown ssid>"))
    }
}
