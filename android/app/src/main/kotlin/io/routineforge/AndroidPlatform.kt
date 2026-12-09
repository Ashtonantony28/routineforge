package io.routineforge

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.VibratorManager
import android.provider.AlarmClock
import android.provider.Settings
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.view.KeyEvent
import androidx.core.app.NotificationCompat
import io.routineforge.engine.Item
import io.routineforge.engine.Outcome
import io.routineforge.engine.Platform
import io.routineforge.engine.RunContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.net.HttpURLConnection
import java.net.URL
import kotlin.coroutines.resume
import kotlin.math.roundToInt

/**
 * Android implementations of the device actions. Each returns an [Outcome] rather than throwing,
 * so a missing permission is logged ("grant Do Not Disturb access") and later actions still run.
 */
class AndroidPlatform(private val context: Context) : Platform {
    private val audio = context.getSystemService(AudioManager::class.java)
    private val notifications = context.getSystemService(NotificationManager::class.java)
    private val camera = context.getSystemService(CameraManager::class.java)
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var torchOn = false
    private var tts: TextToSpeech? = null

    /**
     * Set while a user-initiated run has a visible activity or tile that may start screens.
     * When null, screen-opening actions become tap-to-open notifications (Android blocks
     * background activity starts).
     */
    @Volatile var launcher: ((Intent) -> Boolean)? = null

    override val supported = SUPPORTED

    init {
        notifications.createNotificationChannel(NotificationChannel(CH_AUTOMATIONS, "Automation notifications", NotificationManager.IMPORTANCE_DEFAULT))
        notifications.createNotificationChannel(NotificationChannel(CH_TAP, "Tap to open", NotificationManager.IMPORTANCE_HIGH))
        runCatching {
            camera.registerTorchCallback(object : CameraManager.TorchCallback() {
                override fun onTorchModeChanged(cameraId: String, enabled: Boolean) { torchOn = enabled }
            }, main)
        }
    }

    override suspend fun perform(action: Item, ctx: RunContext): Outcome = when (action.type) {
        "notify" -> notify(action.str("title"), action.str("text"))
        "speak" -> speak(action.str("text"))
        "vibrate" -> vibrate(action.str("pattern"))
        "flashlight" -> torch(action.str("state"))
        "ringer_mode" -> ringer(action.str("mode"))
        "dnd" -> dnd(action.str("mode"))
        "volume" -> volume(action.str("stream"), action.int("percent"))
        "brightness" -> brightness(action.str("mode"), action.int("percent"))
        "auto_rotate" -> setSystem(Settings.System.ACCELEROMETER_ROTATION, if (action.bool("enabled")) 1 else 0)
        "open_app" -> context.packageManager.getLaunchIntentForPackage(action.str("package"))
            ?.let { open(it, "Open ${action.str("package").substringAfterLast('.')}", ctx) }
            ?: Outcome.Failed("${action.str("package")} is not installed")
        "open_url" -> open(Intent(Intent.ACTION_VIEW, Uri.parse(action.str("url"))), "Open ${Uri.parse(action.str("url")).host}", ctx)
        "open_settings" -> open(settingsIntent(action.str("panel")), "Open ${action.str("panel")} settings", ctx)
        "set_alarm" -> open(Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, action.int("hour")).putExtra(AlarmClock.EXTRA_MINUTES, action.int("minute"))
            .putExtra(AlarmClock.EXTRA_MESSAGE, action.str("label")).putExtra(AlarmClock.EXTRA_SKIP_UI, true),
            "Set alarm %02d:%02d".format(action.int("hour"), action.int("minute")), ctx)
        "set_timer" -> open(Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, action.int("seconds")).putExtra(AlarmClock.EXTRA_MESSAGE, action.str("label"))
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true), "Start timer: ${action.str("label")}", ctx)
        "clipboard" -> withContext(Dispatchers.Main) {
            context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("RoutineForge", action.str("text")))
            Outcome.Done
        }
        "webhook" -> webhook(action.str("method"), action.str("url"), action.str("body"))
        "media" -> media(action.str("command"))
        else -> Outcome.Failed("unsupported action ${action.type}")
    }

    private fun notify(title: String, text: String): Outcome {
        if (!notifications.areNotificationsEnabled()) return Outcome.Failed("notifications are off for RoutineForge")
        val n = NotificationCompat.Builder(context, CH_AUTOMATIONS).setSmallIcon(R.drawable.ic_tile)
            .setContentTitle(title).setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setAutoCancel(true).build()
        notifications.notify(nextId(), n)
        return Outcome.Done
    }

    private suspend fun speak(text: String): Outcome {
        val engine = tts ?: initTts() ?: return Outcome.Failed("text-to-speech unavailable")
        tts = engine
        val spoken = withTimeoutOrNull(60_000) {
            suspendCancellableCoroutine { cont ->
                val id = "rf-${SystemClock.uptimeMillis()}"
                engine.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(utteranceId: String?) {}
                    override fun onDone(utteranceId: String?) { if (utteranceId == id && cont.isActive) cont.resume(true) }
                    @Deprecated("Deprecated in Java")
                    override fun onError(utteranceId: String?) { if (utteranceId == id && cont.isActive) cont.resume(false) }
                })
                engine.speak(text, TextToSpeech.QUEUE_ADD, null, id)
            }
        }
        return if (spoken == true) Outcome.Done else Outcome.Failed("speech did not finish")
    }

    private suspend fun initTts(): TextToSpeech? = withTimeoutOrNull(10_000) {
        suspendCancellableCoroutine { cont ->
            var engine: TextToSpeech? = null
            engine = TextToSpeech(context) { status ->
                if (cont.isActive) cont.resume(if (status == TextToSpeech.SUCCESS) engine else null)
            }
        }
    }

    private fun vibrate(pattern: String): Outcome {
        val v = context.getSystemService(VibratorManager::class.java).defaultVibrator
        val effect = when (pattern) {
            "long" -> VibrationEffect.createOneShot(800, VibrationEffect.DEFAULT_AMPLITUDE)
            "double" -> VibrationEffect.createWaveform(longArrayOf(0, 150, 120, 150), -1)
            else -> VibrationEffect.createOneShot(150, VibrationEffect.DEFAULT_AMPLITUDE)
        }
        v.vibrate(effect)
        return Outcome.Done
    }

    private fun torch(state: String): Outcome {
        val id = camera.cameraIdList.firstOrNull {
            camera.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
        } ?: return Outcome.Failed("no flash unit")
        val on = when (state) { "on" -> true; "off" -> false; else -> !torchOn }
        camera.setTorchMode(id, on)
        torchOn = on
        return Outcome.Done
    }

    private fun needsPolicy(): Outcome? =
        if (notifications.isNotificationPolicyAccessGranted) null else Outcome.Failed("grant Do Not Disturb access in RoutineForge > Permissions")

    private fun ringer(mode: String): Outcome {
        needsPolicy()?.let { return it }
        audio.ringerMode = when (mode) {
            "silent" -> AudioManager.RINGER_MODE_SILENT
            "vibrate" -> AudioManager.RINGER_MODE_VIBRATE
            else -> AudioManager.RINGER_MODE_NORMAL
        }
        return Outcome.Done
    }

    private fun dnd(mode: String): Outcome {
        needsPolicy()?.let { return it }
        notifications.setInterruptionFilter(when (mode) {
            "priority" -> NotificationManager.INTERRUPTION_FILTER_PRIORITY
            "alarms" -> NotificationManager.INTERRUPTION_FILTER_ALARMS
            "total_silence" -> NotificationManager.INTERRUPTION_FILTER_NONE
            else -> NotificationManager.INTERRUPTION_FILTER_ALL
        })
        return Outcome.Done
    }

    private fun volume(stream: String, percent: Int): Outcome {
        val s = when (stream) {
            "ring" -> AudioManager.STREAM_RING
            "notification" -> AudioManager.STREAM_NOTIFICATION
            "alarm" -> AudioManager.STREAM_ALARM
            else -> AudioManager.STREAM_MUSIC
        }
        val max = audio.getStreamMaxVolume(s)
        return try {
            audio.setStreamVolume(s, (percent / 100.0 * max).roundToInt(), 0)
            Outcome.Done
        } catch (e: SecurityException) {
            Outcome.Failed("changing $stream volume during Do Not Disturb needs DND access")
        }
    }

    private fun brightness(mode: String, percent: Int): Outcome {
        if (mode == "auto") return setSystem(Settings.System.SCREEN_BRIGHTNESS_MODE, Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC)
        val r = setSystem(Settings.System.SCREEN_BRIGHTNESS_MODE, Settings.System.SCREEN_BRIGHTNESS_MODE_MANUAL)
        if (r != Outcome.Done) return r
        // Settings value is 0-255 on the S26; One UI maps it to the slider on a perceptual curve.
        return setSystem(Settings.System.SCREEN_BRIGHTNESS, (percent / 100.0 * 255).roundToInt().coerceIn(1, 255))
    }

    private fun setSystem(key: String, value: Int): Outcome {
        if (!Settings.System.canWrite(context)) return Outcome.Failed("grant Modify system settings in RoutineForge > Permissions")
        Settings.System.putInt(context.contentResolver, key, value)
        return Outcome.Done
    }

    private fun settingsIntent(panel: String): Intent = Intent(when (panel) {
        "wifi" -> Settings.Panel.ACTION_WIFI
        "internet" -> Settings.Panel.ACTION_INTERNET_CONNECTIVITY
        "nfc" -> Settings.Panel.ACTION_NFC
        "volume" -> Settings.Panel.ACTION_VOLUME
        "bluetooth" -> Settings.ACTION_BLUETOOTH_SETTINGS
        "battery_saver" -> Settings.ACTION_BATTERY_SAVER_SETTINGS
        "location" -> Settings.ACTION_LOCATION_SOURCE_SETTINGS
        else -> Settings.ACTION_SETTINGS
    })

    /** Start a screen now if a user-initiated run allows it, else post a tap-to-open notification. */
    private fun open(intent: Intent, label: String, ctx: RunContext): Outcome {
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val direct = launcher
        if (ctx.userInitiated && direct != null && runCatching { direct(intent) }.getOrDefault(false)) return Outcome.Done
        val pi = PendingIntent.getActivity(context, nextId(), intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(context, CH_TAP).setSmallIcon(R.drawable.ic_tile)
            .setContentTitle(label).setContentText("${ctx.automation.name}: tap to open")
            .setContentIntent(pi).setAutoCancel(true).setPriority(NotificationCompat.PRIORITY_HIGH).build()
        notifications.notify(nextId(), n)
        return Outcome.Skipped("posted tap-to-open notification")
    }

    private suspend fun webhook(method: String, url: String, body: String): Outcome = withContext(Dispatchers.IO) {
        val conn = URL(url).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = 10_000
            conn.readTimeout = 10_000
            conn.setRequestProperty("User-Agent", "RoutineForge/0.1")
            if (method == "POST") {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", if (body.trimStart().startsWith("{")) "application/json" else "text/plain; charset=utf-8")
                conn.outputStream.use { it.write(body.toByteArray()) }
            }
            val code = conn.responseCode
            if (code in 200..399) Outcome.Done else Outcome.Failed("HTTP $code")
        } finally {
            conn.disconnect()
        }
    }

    private fun media(command: String): Outcome {
        val key = when (command) {
            "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            "pause" -> KeyEvent.KEYCODE_MEDIA_PAUSE
            "next" -> KeyEvent.KEYCODE_MEDIA_NEXT
            "previous" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, key))
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, key))
        return Outcome.Done
    }

    private var counter = 1000
    @Synchronized private fun nextId() = ++counter

    companion object {
        const val CH_AUTOMATIONS = "automations"
        const val CH_TAP = "tap_to_open"
        /** Must equal the catalogue's actions minus the engine-handled ones (checked by a unit test). */
        val SUPPORTED = setOf(
            "notify", "speak", "vibrate", "flashlight", "ringer_mode", "dnd", "volume", "brightness", "auto_rotate",
            "open_app", "open_url", "open_settings", "set_alarm", "set_timer", "clipboard", "webhook", "media",
        )
    }
}
