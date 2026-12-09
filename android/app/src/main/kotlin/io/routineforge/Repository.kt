package io.routineforge

import android.content.Context
import io.routineforge.engine.Automation
import io.routineforge.engine.Catalogue
import io.routineforge.engine.Report
import io.routineforge.engine.Validator
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File

/** Installed automations, one validated JSON file each under files/automations/. */
class Repository(context: Context) {
    private val dir = File(context.filesDir, "automations").apply { mkdirs() }
    private val validator = Validator()
    private val pretty = Json { prettyPrint = true }

    fun all(): List<Automation> = dir.listFiles { f -> f.extension == "json" }.orEmpty().sortedBy { it.name }
        .mapNotNull { f -> runCatching { Automation.from(Json.parseToJsonElement(f.readText()).jsonObject) }.getOrNull() }

    data class Preview(val report: Report, val automations: List<Automation>)

    /** Validate an automation or bundle without installing it. */
    fun preview(text: String): Preview {
        val report = validator.validate(text)
        if (!report.ok) return Preview(report, emptyList())
        val o = Json.parseToJsonElement(text).jsonObject
        val list = if (o["schema"]?.jsonPrimitive?.content == Catalogue.BUNDLE_ID)
            (o.getValue("automations") as JsonArray).map { Automation.from(it.jsonObject) }
        else listOf(Automation.from(o))
        return Preview(report, list)
    }

    fun install(automations: List<Automation>) {
        for (a in automations) File(dir, "${a.id}.json").writeText(pretty.encodeToString(JsonObject.serializer(), a.json))
    }

    fun setEnabled(id: String, enabled: Boolean) {
        val f = File(dir, "$id.json")
        val o = Json.parseToJsonElement(f.readText()).jsonObject
        f.writeText(pretty.encodeToString(JsonObject.serializer(), JsonObject(o + ("enabled" to JsonPrimitive(enabled)))))
    }

    fun delete(id: String) { File(dir, "$id.json").delete() }

    fun json(id: String): String = File(dir, "$id.json").readText()
}
