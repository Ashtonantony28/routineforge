package io.routineforge.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.routineforge.engine.Automation
import io.routineforge.engine.Catalogue
import io.routineforge.engine.Item
import io.routineforge.engine.Report

@Composable
fun RfTheme(content: @Composable () -> Unit) {
    val scheme = if (isSystemInDarkTheme()) darkColorScheme(primary = Color(0xFFF5B942), secondary = Color(0xFF8FB3E0))
    else lightColorScheme(primary = Color(0xFF1F3A5F), secondary = Color(0xFFB9821F))
    MaterialTheme(colorScheme = scheme, content = content)
}

fun summarize(i: Item): String = buildString {
    append(i.type.replace('_', ' '))
    val vals = i.fields.filterKeys { it != "type" }.values.map { it.toString().trim('"') }.filter { it.isNotEmpty() && it != "[]" }
    if (vals.isNotEmpty()) append(" · ").append(vals.joinToString(", ").take(60))
}

fun permissionsOf(a: Automation, cat: Catalogue = Catalogue.default): Set<String> =
    (a.triggers.map { "triggers" to it } + a.conditions.map { "conditions" to it } + a.actions.map { "actions" to it })
        .flatMap { (s, i) -> cat.spec(s, i.type)?.permissions.orEmpty() }.toSet()

@Composable
fun AutomationSummary(a: Automation) {
    Text(a.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
    Text(a.description, style = MaterialTheme.typography.bodyMedium)
    Spacer(Modifier.height(4.dp))
    Text("When: " + a.triggers.joinToString(" or ") { summarize(it) }, style = MaterialTheme.typography.bodySmall)
    if (a.conditions.isNotEmpty()) Text("If: " + a.conditions.joinToString(" and ") { summarize(it) }, style = MaterialTheme.typography.bodySmall)
    Text("Do: " + a.actions.joinToString(" → ") { it.type.replace('_', ' ') }, style = MaterialTheme.typography.bodySmall)
}

@Composable
fun ReportView(report: Report) {
    if (report.issues.isEmpty()) return
    Card(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.padding(12.dp)) {
            for (issue in report.issues) Text(
                (if (issue.isError) "✗ " else "⚠ ") + "${issue.code} ${issue.message}",
                color = if (issue.isError) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}
