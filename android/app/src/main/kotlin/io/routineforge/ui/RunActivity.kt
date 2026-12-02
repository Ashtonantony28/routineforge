package io.routineforge.ui

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import io.routineforge.RoutineForgeApp
import io.routineforge.engine.Event

/** Invisible activity behind home-screen shortcuts: runs a manual automation in the foreground. */
class RunActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = RoutineForgeApp.of(this)
        val id = intent.getStringExtra(EXTRA_ID)
        if (id == null) { finish(); return }
        app.platform.launcher = { i -> startActivity(i); true }
        app.dispatch(Event.Manual(id)) { runOnUiThread { app.platform.launcher = null; finish() } }
    }

    companion object {
        const val EXTRA_ID = "id"
        const val ACTION = "io.routineforge.RUN"
        fun intent(activity: Activity, id: String) =
            Intent(activity, RunActivity::class.java).setAction(ACTION).putExtra(EXTRA_ID, id)
    }
}
