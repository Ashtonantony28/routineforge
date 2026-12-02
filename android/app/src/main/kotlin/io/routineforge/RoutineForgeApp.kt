package io.routineforge

import android.app.Application
import android.content.Context
import io.routineforge.engine.Engine
import io.routineforge.engine.Event
import io.routineforge.engine.RunRecord
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Process-wide wiring: storage, the engine and the Android implementations of its interfaces. */
class RoutineForgeApp : Application() {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    lateinit var log: ActivityLog
    lateinit var repo: Repository
    lateinit var platform: AndroidPlatform
    lateinit var state: AndroidState
    lateinit var engine: Engine
    lateinit var scheduler: Scheduler

    override fun onCreate() {
        super.onCreate()
        log = ActivityLog(this)
        repo = Repository(this)
        state = AndroidState(this)
        platform = AndroidPlatform(this)
        engine = Engine(state, platform, PrefsVariables(this), log::add)
        scheduler = Scheduler(this)
        reload()
        AutomationService.start(this)
    }

    /** Re-read automations after any install/toggle/delete and reschedule time triggers. */
    fun reload() {
        engine.automations = repo.all()
        scheduler.rescheduleAll(engine.automations)
    }

    fun dispatch(event: Event, done: (List<RunRecord>) -> Unit = {}) {
        scope.launch {
            val records = engine.dispatch(event)
            records.forEach { r -> log.add("${r.automationId}: ${if (r.ran) "ran (${r.outcomes.joinToString { it.first }})" else r.reason}") }
            done(records)
        }
    }

    companion object {
        fun of(context: Context) = context.applicationContext as RoutineForgeApp
    }
}
