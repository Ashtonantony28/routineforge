package io.routineforge.ui

import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.ShortcutInfo
import android.content.pm.ShortcutManager
import android.graphics.drawable.Icon
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.runtime.DisposableEffect
import io.routineforge.Permissions
import io.routineforge.Repository
import io.routineforge.RoutineForgeApp
import io.routineforge.ai.PhoneGenerator
import io.routineforge.ai.SecretStore
import io.routineforge.engine.Automation
import io.routineforge.engine.Pack
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { RfTheme { Surface(Modifier.fillMaxSize()) { MainScreen(this) } } }
    }

    override fun onResume() {
        super.onResume()
        // While the app is open, manual runs may start screens directly.
        RoutineForgeApp.of(this).platform.launcher = { i -> startActivity(i); true }
    }

    override fun onPause() {
        RoutineForgeApp.of(this).platform.launcher = null
        super.onPause()
    }

    fun pinShortcut(a: Automation) {
        val sm = getSystemService(ShortcutManager::class.java)
        val info = ShortcutInfo.Builder(this, "run-${a.id}").setShortLabel(a.name.take(24))
            .setIcon(Icon.createWithResource(this, io.routineforge.R.drawable.ic_launcher))
            .setIntent(RunActivity.intent(this, a.id)).build()
        sm.requestPinShortcut(info, null)
    }
}

/** Bumped after any change so lists re-read storage. */
private val version = mutableIntStateOf(0)

@Composable
fun MainScreen(activity: MainActivity) {
    var tab by remember { mutableIntStateOf(0) }
    val tabs = listOf("Automations", "Create", "Permissions", "Log")
    Column(Modifier.safeDrawingPadding()) {
        TabRow(selectedTabIndex = tab) {
            tabs.forEachIndexed { i, t -> Tab(selected = tab == i, onClick = { tab = i }, text = { Text(t) }) }
        }
        when (tab) {
            0 -> AutomationsTab(activity)
            1 -> CreateTab()
            2 -> PermissionsTab()
            else -> LogTab()
        }
    }
}

@Composable
fun AutomationsTab(activity: MainActivity) {
    val app = RoutineForgeApp.of(LocalContext.current)
    val v = version.intValue
    val list = remember(v) { app.repo.all() }
    var message by remember { mutableStateOf<String?>(null) }
    Column(Modifier.padding(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = {
                val clip = activity.getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.text?.toString()
                message = if (clip.isNullOrBlank()) "Copy a RoutineForge link first" else {
                    activity.startActivity(Intent(activity, ImportActivity::class.java).setAction(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, clip))
                    null
                }
            }) { Text("Paste link") }
            OutlinedButton(onClick = {
                val text = activity.assets.open("starter-library.json").bufferedReader().readText()
                activity.startActivity(Intent(activity, ImportActivity::class.java).setAction(Intent.ACTION_SEND)
                    .putExtra(Intent.EXTRA_TEXT, Pack.encode(text)))
            }) { Text("Starter library") }
        }
        message?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (list.isEmpty()) Text("No automations yet. Paste a link, install the starter library, or describe one on the Create tab.",
            Modifier.padding(top = 16.dp))
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
            items(list, key = { it.id }) { a -> AutomationCard(activity, app, a) }
        }
    }
}

@Composable
fun AutomationCard(activity: MainActivity, app: RoutineForgeApp, a: Automation) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { AutomationSummary(a) }
                Switch(checked = a.enabled, onCheckedChange = {
                    app.repo.setEnabled(a.id, it); app.reload(); version.intValue++
                })
            }
            Row {
                if (a.triggers.any { it.type == "manual" }) {
                    TextButton(onClick = { app.dispatch(io.routineforge.engine.Event.Manual(a.id)) }) { Text("Run") }
                    TextButton(onClick = { activity.pinShortcut(a) }) { Text("Add to home") }
                }
                TextButton(onClick = {
                    val share = Intent(Intent.ACTION_SEND).setType("text/plain")
                        .putExtra(Intent.EXTRA_TEXT, "routineforge://import?d=" + Pack.encode(app.repo.json(a.id)))
                    activity.startActivity(Intent.createChooser(share, "Share automation"))
                }) { Text("Share") }
                TextButton(onClick = { app.repo.delete(a.id); app.reload(); version.intValue++ }) { Text("Delete") }
            }
        }
    }
}

@Composable
fun CreateTab() {
    val context = LocalContext.current
    val app = RoutineForgeApp.of(context)
    val secrets = remember { SecretStore(context) }
    var hasKey by remember { mutableStateOf(secrets.get() != null) }
    var keyInput by remember { mutableStateOf("") }
    var request by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var preview by remember { mutableStateOf<Repository.Preview?>(null) }
    var json by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    Column(Modifier.padding(12.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Describe an automation", style = MaterialTheme.typography.titleLarge)
        Text("Claude writes it, RoutineForge checks it, you review it before it installs.", style = MaterialTheme.typography.bodySmall)
        if (!hasKey) {
            OutlinedTextField(keyInput, { keyInput = it }, label = { Text("Anthropic API key") },
                visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
            Button(enabled = keyInput.startsWith("sk-"), onClick = { secrets.put(keyInput.trim()); hasKey = true; keyInput = "" }) { Text("Save key on this phone") }
        } else {
            OutlinedTextField(request, { request = it }, label = { Text("e.g. when I plug in after 11pm, silence everything") },
                minLines = 3, modifier = Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Button(enabled = request.isNotBlank() && !busy, onClick = {
                    busy = true; error = null; preview = null
                    scope.launch {
                        try {
                            val r = PhoneGenerator(context, secrets.get()!!).generate(request)
                            json = r.json
                            preview = app.repo.preview(r.json.orEmpty())
                        } catch (e: Exception) {
                            error = e.message ?: e.javaClass.simpleName
                        } finally { busy = false }
                    }
                }) { Text("Generate") }
                if (busy) CircularProgressIndicator()
                TextButton(onClick = { secrets.clear(); hasKey = false }) { Text("Forget key") }
            }
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        preview?.let { p ->
            ImportScreen(p, onInstall = {
                app.repo.install(p.automations); app.reload(); version.intValue++
                app.log.add("installed generated ${p.automations.joinToString { it.id }}")
                preview = null; request = ""
            }, onCancel = { preview = null })
            json?.let { SelectionContainer { Text(it, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall) } }
        }
    }
}

@Composable
fun PermissionsTab() {
    val context = LocalContext.current
    val app = RoutineForgeApp.of(context)
    var refresh by remember { mutableIntStateOf(0) }
    val needed = remember(version.intValue) { app.repo.all().filter { it.enabled }.flatMap { permissionsOf(it) }.groupingBy { it }.eachCount() }
    val runtime = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { refresh++ }
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(lifecycle) {
        val obs = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_RESUME) refresh++ }
        lifecycle.addObserver(obs); onDispose { lifecycle.removeObserver(obs) }
    }
    LazyColumn(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { Text("Grant what your automations use. Settings screens open for the special ones.", style = MaterialTheme.typography.bodySmall) }
        items(Permissions.entries, key = { it.key }) { e ->
            val ok = remember(refresh) { Permissions.granted(context, e.key) }
            Card(Modifier.fillMaxWidth()) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text((if (ok) "✓ " else "○ ") + e.label)
                        val n = needed[e.key] ?: 0
                        Text(if (e.key == "battery_unrestricted") "Keeps triggers alive on One UI" else "Used by $n enabled automation(s)",
                            style = MaterialTheme.typography.bodySmall)
                    }
                    if (!ok) Button(onClick = {
                        val fine = android.Manifest.permission.ACCESS_FINE_LOCATION
                        val needsRuntime = if (e.key == "location")
                            context.checkSelfPermission(fine) != android.content.pm.PackageManager.PERMISSION_GRANTED
                        else e.runtime.isNotEmpty()
                        // Location is two steps: precise location first, then "Allow all the time" in app settings.
                        if (needsRuntime) runtime.launch(e.runtime.toTypedArray())
                        else e.settings(context)?.let { context.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                    }) { Text("Grant") }
                }
            }
        }
    }
}

@Composable
fun LogTab() {
    val app = RoutineForgeApp.of(LocalContext.current)
    var lines by remember { mutableStateOf(app.log.lines()) }
    LaunchedEffect(Unit) { lines = app.log.lines() }
    Column(Modifier.padding(12.dp)) {
        TextButton(onClick = { lines = app.log.lines() }) { Text("Refresh") }
        LazyColumn { items(lines) { Text(it, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall) } }
    }
}
