package io.routineforge

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import io.routineforge.engine.Event

class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = RoutineForgeApp.of(context)
        val id = intent.getStringExtra(Scheduler.EXTRA_ID) ?: return
        val index = intent.getIntExtra(Scheduler.EXTRA_INDEX, -1)
        val kind = intent.getStringExtra(Scheduler.EXTRA_KIND)
        val event = if (kind == "interval") Event.IntervalFired(id, index) else Event.TimeFired(id, index)
        val pending = goAsync()
        app.dispatch(event) { pending.finish() }
        app.engine.automations.find { it.id == id && it.enabled }?.let { app.scheduler.schedule(it, index) }
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = RoutineForgeApp.of(context)  // Application.onCreate already reloaded, rescheduled, started the service
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            val pending = goAsync()
            app.dispatch(Event.Boot) { pending.finish() }
        }
    }
}
