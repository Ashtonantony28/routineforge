package io.routineforge.engine

import java.time.DayOfWeek
import java.time.LocalDateTime
import java.time.LocalTime

object Time {
    private val dayCodes = listOf("mon", "tue", "wed", "thu", "fri", "sat", "sun")

    fun minutes(hhmm: String): Int = hhmm.substring(0, 2).toInt() * 60 + hhmm.substring(3, 5).toInt()

    /** True if [at] is in [start, end); windows may wrap past midnight. Mirrors validate.in_window. */
    fun inWindow(at: String, start: String, end: String): Boolean {
        val t = minutes(at); val s = minutes(start); val e = minutes(end)
        return if (s < e) t in s until e else t >= s || t < e
    }

    fun code(d: DayOfWeek): String = dayCodes[d.value - 1]

    /** Next moment strictly after [now] at which a `time` trigger fires. */
    fun nextFire(at: String, days: List<String>, now: LocalDateTime): LocalDateTime {
        val time = LocalTime.of(minutes(at) / 60, minutes(at) % 60)
        for (offset in 0..7) {
            val candidate = now.toLocalDate().plusDays(offset.toLong()).atTime(time)
            if (candidate.isAfter(now) && code(candidate.dayOfWeek) in days) return candidate
        }
        error("no day in $days")  // unreachable: the validator requires at least one day
    }
}
