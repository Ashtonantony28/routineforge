package io.routineforge.engine

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.jsonPrimitive

data class Issue(val code: String, val path: String, val message: String) {
    val isError: Boolean get() = code.startsWith("E")
    override fun toString() = "$code $path: $message"
}

data class Report(val issues: List<Issue>, val permissions: Set<String>) {
    val ok: Boolean get() = issues.none { it.isError }
    val codes: List<String> get() = issues.map { it.code }.toSortedSet().toList()
    val errors: List<Issue> get() = issues.filter { it.isError }
    val warnings: List<Issue> get() = issues.filterNot { it.isError }
}

/**
 * Kotlin twin of `routineforge.validate` (ADR 0004). Same rule codes, same never-fires logic; the
 * shared fixtures in `tests/fixtures/expected.json` must produce identical code sets in both.
 * The phone re-validates every import, so a hand-edited or corrupted link can never install.
 */
class Validator(private val cat: Catalogue = Catalogue.default) {

    private val timeRe = Regex("^([01][0-9]|2[0-3]):[0-5][0-9]$")
    private val urlRe = Regex("^https://[^\\s]+$")
    private val packageRe = Regex("^$|^[a-zA-Z][a-zA-Z0-9_]*(\\.[a-zA-Z][a-zA-Z0-9_]*)+$")
    private val slugRe = Regex("^[a-z0-9][a-z0-9_-]{0,47}$")
    private val placeholderRe = Regex("\\{([a-z0-9_]+)\\}")

    fun validate(text: String): Report = try {
        validate(Json.parseToJsonElement(text))
    } catch (e: Exception) {
        Report(listOf(Issue("E001", "$", "not JSON: ${e.message}")), emptySet())
    }

    fun validate(doc: JsonElement): Report {
        val o = doc as? JsonObject
        val isBundle = o?.get("schema")?.let { (it as? JsonPrimitive)?.contentOrNullString() } == Catalogue.BUNDLE_ID
        val schemaIssues = mutableListOf<Issue>()
        if (isBundle) checkBundle(o!!, schemaIssues) else checkAutomation(doc, "$", schemaIssues)
        if (schemaIssues.isNotEmpty()) return Report(schemaIssues, emptySet())
        if (!isBundle) return lint(Automation.from(o!!), "$", null, emptySet())

        val autos = (o!!.getValue("automations") as JsonArray).map { Automation.from(it as JsonObject) }
        val ids = autos.map { it.id }.toSet()
        val bundleVars = autos.flatMap { a -> a.actions.filter { it.type == "set_variable" }.map { it.str("name") } }.toSet()
        val issues = mutableListOf<Issue>()
        val perms = mutableSetOf<String>()
        val seen = mutableSetOf<String>()
        autos.forEachIndexed { i, a ->
            if (!seen.add(a.id)) issues += Issue("E010", "$.automations[$i].id", "Duplicate automation id in bundle: ${a.id}")
            val r = lint(a, "$.automations[$i]", ids, bundleVars)
            issues += r.issues
            perms += r.permissions
        }
        issues += conflicts(autos)
        return Report(issues, perms)
    }

    // ---- schema ------------------------------------------------------------------------------

    private fun JsonPrimitive.contentOrNullString(): String? = if (isString) content else null

    private fun checkBundle(o: JsonObject, out: MutableList<Issue>) {
        exactKeys(o, setOf("schema", "name", "automations"), "$", out)
        str(o["name"], "$.name", 80, out)
        val arr = o["automations"] as? JsonArray
        if (arr == null) { out += Issue("E001", "$.automations", "must be an array"); return }
        if (arr.size !in 1..100) out += Issue("E001", "$.automations", "must have 1-100 automations")
        arr.forEachIndexed { i, a -> checkAutomation(a, "$.automations[$i]", out) }
    }

    private val topKeys = setOf("schema", "id", "name", "description", "enabled", "tags", "triggers", "conditions", "actions")

    private fun checkAutomation(doc: JsonElement, p: String, out: MutableList<Issue>) {
        val o = doc as? JsonObject
        if (o == null) { out += Issue("E001", p, "must be an object"); return }
        exactKeys(o, topKeys, p, out)
        val schema = (o["schema"] as? JsonPrimitive)?.contentOrNullString()
        if (o.containsKey("schema") && schema != cat.schemaId) out += Issue("E001", "$p.schema", "must be ${cat.schemaId}")
        if (o.containsKey("id")) pattern(o["id"], "$p.id", slugRe, 48, out)
        if (o.containsKey("name")) str(o["name"], "$p.name", 80, out)
        if (o.containsKey("description")) str(o["description"], "$p.description", 500, out)
        if (o.containsKey("enabled") && (o["enabled"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == null)
            out += Issue("E001", "$p.enabled", "must be a boolean")
        (o["tags"])?.let { tags ->
            val arr = tags as? JsonArray
            if (arr == null || arr.size > 8) out += Issue("E001", "$p.tags", "must be an array of at most 8")
            else arr.forEachIndexed { i, t -> pattern(t, "$p.tags[$i]", slugRe, 48, out) }
        }
        val bounds = mapOf("triggers" to 1..8, "conditions" to 0..8, "actions" to 1..30)
        for ((section, range) in bounds) {
            val el = o[section] ?: continue
            val arr = el as? JsonArray
            if (arr == null) { out += Issue("E001", "$p.$section", "must be an array"); continue }
            if (arr.size !in range) out += Issue("E001", "$p.$section", "must have ${range.first}-${range.last} items")
            arr.forEachIndexed { i, item -> checkItem(section, item, "$p.$section[$i]", out) }
        }
    }

    private fun checkItem(section: String, el: JsonElement, p: String, out: MutableList<Issue>) {
        val o = el as? JsonObject
        if (o == null) { out += Issue("E001", p, "must be an object"); return }
        val type = (o["type"] as? JsonPrimitive)?.contentOrNullString()
        val spec = type?.let { cat.spec(section, it) }
        if (spec == null) {
            val known = cat.sections.getValue(section).keys.sorted()
            out += Issue("E001", p, "unknown ${section.dropLast(1)} type '$type'; expected one of $known")
            return
        }
        exactKeys(o, setOf("type") + spec.fields.map { it.name }, p, out)
        for (f in spec.fields) {
            val v = o[f.name] ?: continue
            val fp = "$p.${f.name}"
            when (f.kind) {
                "str" -> str(v, fp, 500, out)
                "int" -> {
                    val n = (v as? JsonPrimitive)?.takeIf { !it.isString && it !is JsonNull }?.content?.toIntOrNull()
                    if (n == null) out += Issue("E001", fp, "must be an integer")
                    else if ((f.min != null && n < f.min) || (f.max != null && n > f.max))
                        out += Issue("E001", fp, "$n is outside ${f.min}..${f.max}")
                }
                "bool" -> if ((v as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == null)
                    out += Issue("E001", fp, "must be a boolean")
                "enum" -> {
                    val s = (v as? JsonPrimitive)?.contentOrNullString()
                    if (s !in f.enum) out += Issue("E001", fp, "'$s' is not one of ${f.enum}")
                }
                "days" -> {
                    val arr = v as? JsonArray
                    val days = arr?.map { (it as? JsonPrimitive)?.contentOrNullString() }
                    if (days == null || days.size !in 1..7 || days.toSet().size != days.size || days.any { it !in cat.days })
                        out += Issue("E001", fp, "must be 1-7 distinct days from ${cat.days}")
                }
                "time" -> pattern(v, fp, timeRe, 5, out)
                "url" -> pattern(v, fp, urlRe, 2000, out)
                "package" -> pattern(v, fp, packageRe, 200, out)
                "slug" -> pattern(v, fp, slugRe, 48, out)
                else -> out += Issue("E001", fp, "unknown field kind ${f.kind}")
            }
        }
    }

    private fun exactKeys(o: JsonObject, want: Set<String>, p: String, out: MutableList<Issue>) {
        (want - o.keys).sorted().forEach { out += Issue("E001", p, "'$it' is a required property") }
        (o.keys - want).sorted().forEach { out += Issue("E001", p, "unexpected property '$it'") }
    }

    private fun str(v: JsonElement?, p: String, max: Int, out: MutableList<Issue>) {
        val s = (v as? JsonPrimitive)?.contentOrNullString()
        if (s == null) out += Issue("E001", p, "must be a string")
        else if (s.length > max) out += Issue("E001", p, "longer than $max characters")
    }

    private fun pattern(v: JsonElement?, p: String, re: Regex, max: Int, out: MutableList<Issue>) {
        val s = (v as? JsonPrimitive)?.contentOrNullString()
        if (s == null) out += Issue("E001", p, "must be a string")
        else if (s.length > max || !re.matches(s)) out += Issue("E001", p, "'$s' does not match ${re.pattern}")
    }

    // ---- lint (same rules and codes as validate.py) ------------------------------------------

    fun lint(a: Automation, p: String, bundleIds: Set<String>?, bundleVars: Set<String>): Report {
        val issues = mutableListOf<Issue>()
        val perms = mutableSetOf<String>()
        for ((section, items) in listOf("triggers" to a.triggers, "conditions" to a.conditions, "actions" to a.actions))
            items.forEach { perms += cat.spec(section, it.type)!!.permissions }

        val definedVars = a.actions.filter { it.type == "set_variable" }.map { it.str("name") }.toSet() + bundleVars
        val background = a.triggers.any { cat.spec("triggers", it.type)!!.background }

        a.conditions.forEachIndexed { i, c ->
            if (c.type == "time_window" && c.str("start") == c.str("end"))
                issues += Issue("E011", "$p.conditions[$i]", "time_window start equals end")
        }

        var totalWait = 0
        a.actions.forEachIndexed { i, x ->
            val ap = "$p.actions[$i]"
            when (x.type) {
                "run_automation" -> {
                    val target = x.str("id")
                    if (target == a.id) issues += Issue("E012", ap, "run_automation calls itself")
                    else if (bundleIds != null && target !in bundleIds) issues += Issue("W012", ap, "run_automation target is not in this bundle: $target")
                }
                "wait" -> totalWait += x.int("seconds")
                "open_app" -> if (x.str("package").isEmpty()) issues += Issue("E014", ap, "open_app needs a package")
                "set_variable" -> if (x.str("name") in cat.builtinPlaceholders) issues += Issue("E026", ap, "set_variable overwrites a built-in placeholder: ${x.str("name")}")
                "webhook" -> if (x.str("method") == "GET" && x.str("body").isNotEmpty()) issues += Issue("W025", ap, "GET webhook has a body; it will be ignored")
            }
            if (cat.spec("actions", x.type)!!.opensUi && background)
                issues += Issue("W020", ap, "Action opens a screen but a trigger fires in the background; it will appear as a tap-to-open notification")
            for (text in texts(x.fields)) for (m in placeholderRe.findAll(text)) {
                val name = m.groupValues[1]
                if (name !in cat.builtinPlaceholders && name !in definedVars)
                    issues += Issue("W016", ap, "Placeholder is neither built-in nor set by set_variable: {$name}")
            }
        }
        val lastWrite = mutableMapOf<String, Int>()
        a.actions.forEachIndexed { i, x ->
            if (x.type == "wait") { lastWrite.clear(); return@forEachIndexed }
            val k = settingKey(x) ?: return@forEachIndexed
            lastWrite[k]?.let { issues += Issue("W031", "$p.actions[$it]", "Overwritten later in the same run with no wait in between; this action has no effect ($k)") }
            lastWrite[k] = i
        }
        if (totalWait > MAX_TOTAL_WAIT_S) issues += Issue("E013", "$p.actions", "Total wait time exceeds 600 s ($totalWait s)")

        a.triggers.forEachIndexed { i, t ->
            if (t.type == "notification" && t.str("package") == OWN_PACKAGE)
                issues += Issue("E015", "$p.triggers[$i]", "Notification trigger listens to RoutineForge itself (feedback loop)")
        }

        val charging = a.conditions.filter { it.type == "charging" }.map { it.bool("is") }
        val dows = a.conditions.filter { it.type == "day_of_week" }.map { it.list("days").toSet() }
        val windows = a.conditions.filter { it.type == "time_window" }
        a.triggers.forEachIndexed { i, t ->
            val tp = "$p.triggers[$i]"
            if (t.type == "charger" && charging.isNotEmpty()) {
                val plugged = t.str("state") == "connected"
                if (charging.any { it != plugged }) issues += Issue("E021", tp, "Charger trigger contradicts charging condition (never fires)")
            }
            if (t.type == "time") {
                val days = t.list("days").toSet()
                if (dows.any { (days intersect it).isEmpty() }) issues += Issue("E022", tp, "Time trigger days never overlap the day_of_week condition (never fires)")
                if (windows.any { w -> w.str("start") != w.str("end") && !Time.inWindow(t.str("at"), w.str("start"), w.str("end")) })
                    issues += Issue("E023", tp, "Time trigger falls outside every time_window condition (never fires)")
            }
        }
        return Report(issues, perms)
    }

    /** Which phone setting an action writes, or null (W030/W031; mirrors `setting_key`). */
    fun settingKey(x: Item): String? = when (x.type) {
        "dnd", "ringer_mode", "brightness", "auto_rotate" -> x.type
        "volume" -> "volume:${x.str("stream")}"
        "flashlight" -> if (x.str("state") != "toggle") "flashlight" else null
        else -> null
    }

    private fun finalSettings(a: Automation): Map<String, JsonObject> {
        val out = mutableMapOf<String, JsonObject>()
        for (x in a.actions) settingKey(x)?.let { out[it] = x.fields }
        return out
    }

    /** W030: two enabled automations share an identical trigger and write one setting differently. */
    private fun conflicts(autos: List<Automation>): List<Issue> {
        val out = mutableListOf<Issue>()
        val finals = autos.map { finalSettings(it) }
        for (i in autos.indices) for (j in i + 1 until autos.size) {
            val a = autos[i]; val b = autos[j]
            if (!(a.enabled && b.enabled)) continue
            if (a.triggers.none { t -> b.triggers.any { u -> t.fields == u.fields } }) continue
            for (k in (finals[i].keys intersect finals[j].keys).sorted())
                if (finals[i].getValue(k) != finals[j].getValue(k))
                    out += Issue("W030", "$.automations[$j]", "Another automation in the bundle fires on the same trigger and sets this to a different value: $k vs ${a.id}")
        }
        return out
    }

    private fun texts(el: JsonElement, top: Boolean = true): List<String> = when (el) {
        is JsonObject -> el.entries.filter { !(top && it.key == "type") }.flatMap { texts(it.value, false) }
        is JsonArray -> el.flatMap { texts(it, false) }
        is JsonPrimitive -> if (el.isString) listOf(el.content) else emptyList()
    }

    companion object {
        const val OWN_PACKAGE = "io.routineforge"
        const val MAX_TOTAL_WAIT_S = 600
    }
}
