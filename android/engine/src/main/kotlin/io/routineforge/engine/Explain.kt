package io.routineforge.engine

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive

/**
 * Kotlin twin of `routineforge.explain`: renders an automation as one plain-English sentence from
 * the catalogue's `say` templates. `tests/fixtures/explain-golden.json` pins identical output.
 */
class Explain(private val cat: Catalogue = Catalogue.default) {

    fun explain(a: Automation): String {
        val whenPart = englishList(a.triggers.map { phrase("triggers", it) }, "or")
        val cond = englishList(a.conditions.map { phrase("conditions", it) }, "and")
        val doPart = a.actions.joinToString(", then ") { phrase("actions", it) }
        val s = "When $whenPart" + (if (cond.isNotEmpty()) ", if $cond" else "") + ": $doPart."
        return if (a.enabled) s else "(Off) $s"
    }

    fun phrase(section: String, item: Item): String {
        val spec = cat.spec(section, item.type) ?: return item.type
        return render(spec.say, item, spec.fields.associate { it.name to it.kind })
    }

    private fun render(t: String, item: Item, kinds: Map<String, String>): String {
        val out = StringBuilder()
        var i = 0
        while (i < t.length) {
            if (t[i] != '{') { out.append(t[i]); i++; continue }
            var depth = 0
            var j = i
            while (true) {
                if (t[j] == '{') depth++
                else if (t[j] == '}') { depth--; if (depth == 0) break }
                j++
            }
            out.append(expr(t.substring(i + 1, j), item, kinds))
            i = j + 1
        }
        return out.toString()
    }

    private fun splitTop(s: String, sep: Char): Int {
        var depth = 0
        s.forEachIndexed { i, ch ->
            when {
                ch == '{' -> depth++
                ch == '}' -> depth--
                ch == sep && depth == 0 -> return i
            }
        }
        return -1
    }

    private fun expr(e: String, item: Item, kinds: Map<String, String>): String {
        val q = splitTop(e, '?')
        if (q < 0) {
            val name = e.substringBefore(':')
            val spec = if (':' in e) e.substringAfter(':') else ""
            return fmt(item.fields.getValue(name), kinds.getValue(name), spec)
        }
        val head = e.substring(0, q)
        val branches = e.substring(q + 1)
        val bar = splitTop(branches, '|')
        val yes = branches.substring(0, bar)
        val no = branches.substring(bar + 1)
        val hit = if ('=' in head) {
            item.fields.getValue(head.substringBefore('=')).jsonPrimitive.content == head.substringAfter('=')
        } else {
            val p = item.fields.getValue(head).jsonPrimitive
            when {
                p.isString -> p.content.isNotEmpty()
                p.booleanOrNull != null -> p.booleanOrNull!!
                else -> p.int != 0
            }
        }
        return render(if (hit) yes else no, item, kinds)
    }

    private fun fmt(v: JsonElement, kind: String, spec: String): String {
        if (spec == "02") return v.jsonPrimitive.int.toString().padStart(2, '0')
        if (spec == "dur") return duration(v.jsonPrimitive.int)
        if (kind == "days") return daysPhrase((v as JsonArray).map { it.jsonPrimitive.content })
        val s = (v as JsonPrimitive).content
        return when (kind) {
            "enum" -> s.replace('_', ' ')
            "str" -> quote(s)
            "url" -> s.removePrefix("https://").let { if (it.length <= MAX_TEXT) it else it.take(MAX_TEXT - 3) + "..." }
            "bool" -> if (v.booleanOrNull == true) "yes" else "no"
            else -> s
        }
    }

    fun daysPhrase(days: List<String>): String {
        val ordered = cat.days.filter { it in days }
        return when {
            ordered.size == 7 -> "every day"
            ordered == cat.days.take(5) -> "on weekdays"
            ordered == cat.days.drop(5) -> "on weekends"
            else -> "on " + englishList(ordered.map { it.replaceFirstChar { c -> c.uppercaseChar() } }, "and")
        }
    }

    companion object {
        const val MAX_TEXT = 60

        fun englishList(parts: List<String>, word: String): String =
            if (parts.size <= 1) parts.joinToString("") else parts.dropLast(1).joinToString(", ") + " $word " + parts.last()

        fun duration(s: Int): String =
            listOf(s / 3600 to "h", s % 3600 / 60 to "min", s % 60 to "s").filter { it.first != 0 }
                .joinToString(" ") { "${it.first} ${it.second}" }

        fun quote(s: String): String = "\"" + (if (s.length > MAX_TEXT) s.take(MAX_TEXT - 3) + "..." else s) + "\""
    }
}
