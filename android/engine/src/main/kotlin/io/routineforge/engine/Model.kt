package io.routineforge.engine

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * A trigger, condition or action. Fields stay as JSON: the catalogue, not a Kotlin class per type,
 * defines the shape (ADR 0002), and the validator has already proven every field is present.
 */
class Item(val type: String, val fields: JsonObject) {
    fun str(name: String): String = fields.getValue(name).jsonPrimitive.content
    fun int(name: String): Int = fields.getValue(name).jsonPrimitive.int
    fun bool(name: String): Boolean = fields.getValue(name).jsonPrimitive.boolean
    fun list(name: String): List<String> = fields.getValue(name).jsonArray.map { it.jsonPrimitive.content }

    override fun toString(): String = "Item($type, $fields)"

    companion object {
        fun of(o: JsonObject) = Item(o.getValue("type").jsonPrimitive.content, o)
    }
}

data class Automation(
    val id: String,
    val name: String,
    val description: String,
    val enabled: Boolean,
    val tags: List<String>,
    val triggers: List<Item>,
    val conditions: List<Item>,
    val actions: List<Item>,
    val json: JsonObject,
) {
    companion object {
        /** Build from a document that already passed [Validator]. */
        fun from(o: JsonObject): Automation {
            fun items(k: String) = (o.getValue(k) as JsonArray).map { Item.of(it.jsonObject) }
            return Automation(
                id = o.getValue("id").jsonPrimitive.content,
                name = o.getValue("name").jsonPrimitive.content,
                description = o.getValue("description").jsonPrimitive.content,
                enabled = o.getValue("enabled").jsonPrimitive.boolean,
                tags = o.getValue("tags").jsonArray.map { it.jsonPrimitive.content },
                triggers = items("triggers"),
                conditions = items("conditions"),
                actions = items("actions"),
                json = o,
            )
        }
    }
}
