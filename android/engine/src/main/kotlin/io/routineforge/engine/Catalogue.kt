package io.routineforge.engine

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** One field of a catalogue item, mirroring `routineforge.catalogue.Field`. */
data class FieldSpec(val name: String, val kind: String, val enum: List<String>, val min: Int?, val max: Int?)

/** A trigger, condition or action type (ADR 0002: generated from the Python catalogue). */
data class ItemSpec(
    val type: String,
    val fields: List<FieldSpec>,
    val permissions: List<String>,
    val opensUi: Boolean,
    val background: Boolean,
    /** Plain-English phrase template rendered by [Explain] (`catalogue.SAY`). */
    val say: String,
)

/**
 * The v1 catalogue, read from `schema/catalogue.json` (bundled as a resource). The engine never
 * hardcodes the list of types: validation is driven by this file, and a test checks that every
 * action type has an executor.
 */
class Catalogue private constructor(root: JsonObject) {
    val schemaId: String = root.getValue("schema").jsonPrimitive.content
    val days: List<String> = root.getValue("days").jsonArray.map { it.jsonPrimitive.content }
    val permissions: Map<String, String> =
        root.getValue("permissions").jsonObject.mapValues { it.value.jsonPrimitive.content }
    val builtinPlaceholders: Set<String> =
        root.getValue("builtin_placeholders").jsonArray.map { it.jsonPrimitive.content }.toSet()
    val sections: Map<String, Map<String, ItemSpec>> =
        listOf("triggers", "conditions", "actions").associateWith { section ->
            root.getValue(section).jsonArray.associate { el ->
                val o = el.jsonObject
                val spec = ItemSpec(
                    type = o.getValue("type").jsonPrimitive.content,
                    fields = o.getValue("fields").jsonArray.map { f ->
                        val fo = f.jsonObject
                        FieldSpec(
                            name = fo.getValue("name").jsonPrimitive.content,
                            kind = fo.getValue("kind").jsonPrimitive.content,
                            enum = fo.getValue("enum").jsonArray.map { it.jsonPrimitive.content },
                            min = fo.getValue("min").jsonPrimitive.intOrNull,
                            max = fo.getValue("max").jsonPrimitive.intOrNull,
                        )
                    },
                    permissions = o.getValue("permissions").jsonArray.map { it.jsonPrimitive.content },
                    opensUi = o.getValue("opens_ui").jsonPrimitive.boolean,
                    background = o.getValue("background").jsonPrimitive.boolean,
                    say = o.getValue("say").jsonPrimitive.content,
                )
                spec.type to spec
            }
        }

    fun spec(section: String, type: String): ItemSpec? = sections[section]?.get(type)

    companion object {
        const val BUNDLE_ID = "routineforge/bundle-v1"

        fun parse(text: String): Catalogue = Catalogue(Json.parseToJsonElement(text).jsonObject)

        /** The catalogue bundled with this build. */
        val default: Catalogue by lazy {
            val stream = Catalogue::class.java.getResourceAsStream("/catalogue.json")
                ?: error("catalogue.json missing from resources")
            parse(stream.bufferedReader(Charsets.UTF_8).readText())
        }
    }
}
