package io.routineforge

import android.app.PendingIntent
import android.content.Intent
import android.service.quicksettings.TileService
import io.routineforge.engine.Event

/** Quick-settings tiles 1-3 fire `tile` triggers. Tapping a tile is user-initiated, so screens may open. */
abstract class SlotTile(private val slot: Int) : TileService() {
    override fun onClick() {
        val app = RoutineForgeApp.of(this)
        app.platform.launcher = { intent ->
            startActivityAndCollapse(PendingIntent.getActivity(this, slot, intent, PendingIntent.FLAG_IMMUTABLE))
            true
        }
        app.dispatch(Event.Tile(slot)) { app.platform.launcher = null }
    }
}

class Tile1 : SlotTile(1)
class Tile2 : SlotTile(2)
class Tile3 : SlotTile(3)
