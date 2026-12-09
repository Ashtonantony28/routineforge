package io.routineforge

import android.content.Context
import java.io.File
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

/** The last 300 lines of what ran, shown on the Log tab and written by the `log` action. */
class ActivityLog(context: Context) {
    private val file = File(context.filesDir, "activity.log")
    private val fmt = DateTimeFormatter.ofPattern("MM-dd HH:mm:ss")

    @Synchronized fun add(line: String) {
        val lines = (if (file.exists()) file.readLines() else emptyList()) + "${LocalDateTime.now().format(fmt)}  $line"
        file.writeText(lines.takeLast(MAX).joinToString("\n") + "\n")
    }

    @Synchronized fun lines(): List<String> = if (file.exists()) file.readLines().reversed() else emptyList()

    companion object { const val MAX = 300 }
}
