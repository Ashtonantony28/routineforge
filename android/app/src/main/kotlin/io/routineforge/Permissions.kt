package io.routineforge

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.PowerManager
import android.provider.Settings

/**
 * The permission checklist. Keys match `routineforge.catalogue.PERMISSIONS`; each one says how to
 * check it and either a runtime permission to request or a Settings screen to open.
 */
object Permissions {
    data class Entry(val key: String, val label: String, val runtime: List<String>, val settings: (Context) -> Intent?)

    private fun appUri(c: Context) = Uri.parse("package:${c.packageName}")

    val entries = listOf(
        Entry("post_notifications", "Show notifications", listOf(Manifest.permission.POST_NOTIFICATIONS)) { null },
        Entry("dnd_access", "Do Not Disturb access", emptyList()) { Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS) },
        Entry("write_settings", "Modify system settings", emptyList()) { Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, appUri(it)) },
        Entry("notification_listener", "Notification access", emptyList()) { Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS) },
        Entry("exact_alarm", "Alarms & reminders", emptyList()) { Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, appUri(it)) },
        Entry("bluetooth_connect", "Nearby devices (Bluetooth names)", listOf(Manifest.permission.BLUETOOTH_CONNECT)) { null },
        Entry("location", "Location all the time (Wi-Fi names)", listOf(Manifest.permission.ACCESS_FINE_LOCATION)) {
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, appUri(it))
        },
        Entry("battery_unrestricted", "Never sleep (One UI battery)", emptyList()) {
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, appUri(it))
        },
    )

    fun granted(c: Context, key: String): Boolean = when (key) {
        "post_notifications" -> has(c, Manifest.permission.POST_NOTIFICATIONS)
        "dnd_access" -> c.getSystemService(NotificationManager::class.java).isNotificationPolicyAccessGranted
        "write_settings" -> Settings.System.canWrite(c)
        "notification_listener" -> c.getSystemService(NotificationManager::class.java)
            .isNotificationListenerAccessGranted(ComponentName(c, NotificationTrigger::class.java))
        "exact_alarm" -> c.getSystemService(AlarmManager::class.java).canScheduleExactAlarms()
        "bluetooth_connect" -> has(c, Manifest.permission.BLUETOOTH_CONNECT)
        "location" -> has(c, Manifest.permission.ACCESS_FINE_LOCATION) && has(c, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
        "battery_unrestricted" -> c.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(c.packageName)
        else -> false
    }

    private fun has(c: Context, p: String) = c.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
}
