package io.routineforge

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import io.routineforge.engine.Automation
import io.routineforge.engine.Time
import java.time.LocalDateTime
import java.time.ZoneId

/**
 * Schedules `time` and `interval` triggers with AlarmManager. Time triggers use exact alarms when
 * the user granted "Alarms & reminders", otherwise Android may deliver them a few minutes late.
 */
class Scheduler(private val context: Context) {
    private val alarms = context.getSystemService(AlarmManager::class.java)
    private val prefs = context.getSharedPreferences("scheduler", Context.MODE_PRIVATE)

    fun rescheduleAll(automations: List<Automation>) {
        // Cancel what was scheduled last time, then schedule the current set.
        prefs.getStringSet(KEY, emptySet())!!.forEach { key ->
            val (id, idx) = key.split('#')
            alarms.cancel(pending(id, idx.toInt(), ""))
        }
        val keys = mutableSetOf<String>()
        for (a in automations.filter { it.enabled }) a.triggers.forEachIndexed { i, t ->
            if (t.type == "time" || t.type == "interval") { schedule(a, i); keys += "${a.id}#$i" }
        }
        prefs.edit().putStringSet(KEY, keys).apply()
    }

    fun schedule(a: Automation, index: Int) {
        val t = a.triggers[index]
        val now = LocalDateTime.now()
        val at = if (t.type == "time") Time.nextFire(t.str("at"), t.list("days"), now) else now.plusMinutes(t.int("minutes").toLong())
        val millis = at.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val pi = pending(a.id, index, t.type)
        if (t.type == "time" && alarms.canScheduleExactAlarms()) alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, pi)
        else alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, pi)
    }

    private fun pending(id: String, index: Int, kind: String): PendingIntent {
        val intent = Intent(context, AlarmReceiver::class.java)
            .setAction("io.routineforge.ALARM/$id/$index")  // unique per trigger so alarms don't collapse
            .putExtra(EXTRA_ID, id).putExtra(EXTRA_INDEX, index).putExtra(EXTRA_KIND, kind)
        return PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    companion object {
        const val KEY = "scheduled"
        const val EXTRA_ID = "id"
        const val EXTRA_INDEX = "index"
        const val EXTRA_KIND = "kind"
    }
}
