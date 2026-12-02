package io.routineforge.engine

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime

class TimeTest {
    @Test fun windows() {
        assertTrue(Time.inWindow("08:00", "08:00", "17:00"))
        assertFalse(Time.inWindow("17:00", "08:00", "17:00"))
        assertTrue(Time.inWindow("23:30", "22:00", "02:00"))
        assertTrue(Time.inWindow("01:59", "22:00", "02:00"))
        assertFalse(Time.inWindow("12:00", "22:00", "02:00"))
    }

    @Test fun nextFire() {
        val wedNight = LocalDateTime.of(2026, 12, 2, 23, 15)  // Wednesday
        assertEquals(LocalDateTime.of(2026, 12, 3, 7, 0), Time.nextFire("07:00", listOf("thu"), wedNight))
        assertEquals(LocalDateTime.of(2026, 12, 2, 23, 30), Time.nextFire("23:30", listOf("wed"), wedNight))
        assertEquals(LocalDateTime.of(2026, 12, 9, 23, 0), Time.nextFire("23:00", listOf("wed"), wedNight))  // strictly after
        assertEquals(LocalDateTime.of(2026, 12, 7, 9, 0), Time.nextFire("09:00", listOf("mon"), wedNight))
    }
}
