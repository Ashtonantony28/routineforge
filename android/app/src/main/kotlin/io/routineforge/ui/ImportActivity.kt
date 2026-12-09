package io.routineforge.ui

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.routineforge.Repository
import io.routineforge.RoutineForgeApp
import io.routineforge.engine.Pack

/** Shows what a link or file would install, with its permissions and warnings, before installing. */
class ImportActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val app = RoutineForgeApp.of(this)
        val text = runCatching { readPayload(intent) }.getOrElse { "" }
        val preview = app.repo.preview(text)
        setContent {
            RfTheme {
                Surface(Modifier.fillMaxSize()) {
                    ImportScreen(preview, onInstall = {
                        app.repo.install(preview.automations)
                        app.reload()
                        app.log.add("installed ${preview.automations.joinToString { it.id }}")
                        startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP))
                        finish()
                    }, onCancel = { finish() })
                }
            }
        }
    }

    private fun readPayload(intent: Intent): String = when {
        intent.action == Intent.ACTION_SEND -> Pack.decode(Pack.payloadFrom(intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty().trim()))
        intent.data?.scheme == "routineforge" -> Pack.decode(Pack.payloadFrom(intent.dataString!!))
        intent.data?.scheme == "content" -> contentResolver.openInputStream(intent.data!!)!!.use { it.bufferedReader().readText() }
        else -> ""
    }
}

@Composable
fun ImportScreen(preview: Repository.Preview, onInstall: () -> Unit, onCancel: () -> Unit) {
    Column(Modifier.safeDrawingPadding().padding(16.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(if (preview.report.ok) "Install ${preview.automations.size} automation(s)?" else "This link can't be installed",
            style = MaterialTheme.typography.headlineSmall)
        ReportView(preview.report)
        for (a in preview.automations) Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(12.dp)) { AutomationSummary(a) } }
        if (preview.report.permissions.isNotEmpty())
            Text("Needs: " + preview.report.permissions.sorted().joinToString(", ") { it.replace('_', ' ') }, style = MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (preview.report.ok) Button(onClick = onInstall) { Text("Install") }
            OutlinedButton(onClick = onCancel) { Text("Cancel") }
        }
    }
}
