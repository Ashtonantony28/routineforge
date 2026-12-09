package io.routineforge

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.wifi.WifiInfo
import android.os.BatteryManager
import android.provider.Settings
import io.routineforge.engine.DeviceState
import io.routineforge.engine.VariableStore
import java.time.LocalDateTime

class AndroidState(private val context: Context) : DeviceState {
    private val battery = context.getSystemService(BatteryManager::class.java)
    private val audio = context.getSystemService(AudioManager::class.java)
    private val connectivity = context.getSystemService(ConnectivityManager::class.java)

    /** Updated by AutomationService's network callback (the only place Android hands out SSIDs). */
    @Volatile var currentSsid: String? = null

    override fun now(): LocalDateTime = LocalDateTime.now()
    override fun battery(): Int = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
    override fun charging(): Boolean {
        val sticky = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val plugged = sticky?.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) ?: 0
        return plugged != 0
    }
    override fun ringerMode(): String = when (audio.ringerMode) {
        AudioManager.RINGER_MODE_SILENT -> "silent"
        AudioManager.RINGER_MODE_VIBRATE -> "vibrate"
        else -> "normal"
    }
    override fun ssid(): String? {
        val caps = connectivity.getNetworkCapabilities(connectivity.activeNetwork) ?: return null
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return null
        return currentSsid ?: (caps.transportInfo as? WifiInfo)?.ssid?.let(::cleanSsid)
    }
    override fun deviceName(): String =
        Settings.Global.getString(context.contentResolver, Settings.Global.DEVICE_NAME) ?: android.os.Build.MODEL

    companion object {
        /** Android quotes SSIDs and returns "<unknown ssid>" without location permission. */
        fun cleanSsid(raw: String): String? = raw.removeSurrounding("\"").takeUnless { it == "<unknown ssid>" || it.isEmpty() }
    }
}

class PrefsVariables(context: Context) : VariableStore {
    private val prefs = context.getSharedPreferences("variables", Context.MODE_PRIVATE)
    override fun get(name: String): String? = prefs.getString(name, null)
    override fun set(name: String, value: String) { prefs.edit().putString(name, value).apply() }
}
