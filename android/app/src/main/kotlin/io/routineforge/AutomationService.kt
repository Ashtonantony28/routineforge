package io.routineforge

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiInfo
import android.os.BatteryManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import io.routineforge.engine.Event
import io.routineforge.ui.MainActivity

/**
 * Foreground service that keeps the broadcast receivers Android only delivers to running apps
 * (charger, screen, battery, Bluetooth) plus the Wi-Fi and headset callbacks. One UI kills
 * background apps aggressively, which is why the user is asked to exempt RoutineForge from
 * battery optimisation.
 */
class AutomationService : Service() {
    private lateinit var app: RoutineForgeApp
    private var lastBattery = -1
    private var lastSsid: String? = null
    private var audioPrimed = false
    private val headsets = mutableSetOf<Int>()

    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            when (intent.action) {
                Intent.ACTION_POWER_CONNECTED -> app.dispatch(Event.Charger(true))
                Intent.ACTION_POWER_DISCONNECTED -> app.dispatch(Event.Charger(false))
                Intent.ACTION_SCREEN_ON -> app.dispatch(Event.Screen(true))
                Intent.ACTION_SCREEN_OFF -> app.dispatch(Event.Screen(false))
                Intent.ACTION_BATTERY_CHANGED -> {
                    val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
                    val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
                    val pct = if (level < 0) -1 else level * 100 / scale
                    if (pct >= 0 && pct != lastBattery) { lastBattery = pct; app.dispatch(Event.Battery(pct)) }
                }
                BluetoothDevice.ACTION_ACL_CONNECTED, BluetoothDevice.ACTION_ACL_DISCONNECTED -> {
                    val device = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
                    val name = if (checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED)
                        runCatching { device?.name }.getOrNull().orEmpty() else ""
                    app.dispatch(Event.Bluetooth(name, intent.action == BluetoothDevice.ACTION_ACL_CONNECTED))
                }
            }
        }
    }

    private val headsetTypes = setOf(
        AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES, AudioDeviceInfo.TYPE_USB_HEADSET,
        AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, AudioDeviceInfo.TYPE_BLE_HEADSET,
    )
    private val audioCallback = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(added: Array<out AudioDeviceInfo>) {
            val newOnes = added.filter { it.isSink && it.type in headsetTypes && headsets.add(it.id) }
            // The first callback lists devices already connected at startup; don't treat those as events.
            if (audioPrimed && newOnes.isNotEmpty()) app.dispatch(Event.Headset(true))
            audioPrimed = true
        }
        override fun onAudioDevicesRemoved(removed: Array<out AudioDeviceInfo>) {
            if (removed.any { headsets.remove(it.id) } && headsets.isEmpty()) app.dispatch(Event.Headset(false))
        }
    }

    private val networkCallback = object : ConnectivityManager.NetworkCallback(FLAG_INCLUDE_LOCATION_INFO) {
        override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
            val ssid = (caps.transportInfo as? WifiInfo)?.ssid?.let(AndroidState::cleanSsid) ?: return
            if (ssid != lastSsid) {
                lastSsid?.let { app.dispatch(Event.Wifi(it, false)) }
                lastSsid = ssid
                app.state.currentSsid = ssid
                app.dispatch(Event.Wifi(ssid, true))
            }
        }
        override fun onLost(network: Network) {
            lastSsid?.let { app.dispatch(Event.Wifi(it, false)) }
            lastSsid = null
            app.state.currentSsid = null
        }
    }

    override fun onCreate() {
        super.onCreate()
        app = RoutineForgeApp.of(this)
        startForeground(NOTIFICATION_ID, ongoing(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        val filter = IntentFilter().apply {
            listOf(Intent.ACTION_POWER_CONNECTED, Intent.ACTION_POWER_DISCONNECTED, Intent.ACTION_SCREEN_ON, Intent.ACTION_SCREEN_OFF,
                Intent.ACTION_BATTERY_CHANGED, BluetoothDevice.ACTION_ACL_CONNECTED, BluetoothDevice.ACTION_ACL_DISCONNECTED).forEach(::addAction)
        }
        registerReceiver(receiver, filter, RECEIVER_EXPORTED)
        getSystemService(AudioManager::class.java).registerAudioDeviceCallback(audioCallback, Handler(Looper.getMainLooper()))
        getSystemService(ConnectivityManager::class.java).registerNetworkCallback(
            NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(), networkCallback)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int) = START_STICKY

    override fun onDestroy() {
        unregisterReceiver(receiver)
        getSystemService(AudioManager::class.java).unregisterAudioDeviceCallback(audioCallback)
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(networkCallback)
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun ongoing(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH, "RoutineForge running", NotificationManager.IMPORTANCE_MIN))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CH).setSmallIcon(R.drawable.ic_tile)
            .setContentTitle("RoutineForge is watching ${app.engine.automations.count { it.enabled }} automations")
            .setContentIntent(open).setOngoing(true).build()
    }

    companion object {
        const val CH = "service"
        const val NOTIFICATION_ID = 1

        fun start(context: Context) {
            runCatching { context.startForegroundService(Intent(context, AutomationService::class.java)) }
                .onFailure { RoutineForgeApp.of(context).log.add("service not started: ${it.message}") }
        }
    }
}
