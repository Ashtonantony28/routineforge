package io.routineforge.ai

import android.content.Context
import com.anthropic.client.okhttp.AnthropicOkHttpClient
import com.anthropic.core.JsonValue
import com.anthropic.models.messages.JsonOutputFormat
import com.anthropic.models.messages.Message
import com.anthropic.models.messages.MessageCreateParams
import com.anthropic.models.messages.OutputConfig
import com.anthropic.models.messages.StopReason
import com.anthropic.models.messages.ThinkingConfigAdaptive
import io.routineforge.engine.Report
import io.routineforge.engine.Validator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.longOrNull

/**
 * On-phone version of `routineforge.generate` (ADR 0006): same system prompt and structured-output
 * schema (bundled from schema/ as assets), same one-repair loop, validated by the Kotlin twin.
 */
class PhoneGenerator(private val context: Context, private val apiKey: String) {
    data class Result(val json: String?, val report: Report, val calls: Int)

    private val system by lazy { context.assets.open("generator-system-prompt.txt").bufferedReader().readText() }
    private val schema by lazy {
        val tree = Json.parseToJsonElement(context.assets.open("routineforge-v1.structured.json").bufferedReader().readText()) as JsonObject
        JsonOutputFormat.Schema.builder().apply { tree.forEach { (k, v) -> putAdditionalProperty(k, JsonValue.from(plain(v))) } }.build()
    }
    private val validator = Validator()

    suspend fun generate(request: String): Result = withContext(Dispatchers.IO) {
        val client = AnthropicOkHttpClient.builder().apiKey(apiKey).build()
        try {
            val base = MessageCreateParams.builder()
                .model(MODEL)
                .maxTokens(16000L)
                .system(system)
                .thinking(ThinkingConfigAdaptive.builder().build())
                .outputConfig(OutputConfig.builder().effort(OutputConfig.Effort.MEDIUM)
                    .format(JsonOutputFormat.builder().schema(schema).build()).build())
                // Server-side refusal fallback (beta): a classifier decline is retried on another model.
                .putAdditionalHeader("anthropic-beta", FALLBACK_BETA)
                .putAdditionalBodyProperty("fallbacks", JsonValue.from("default"))
                .addUserMessage(request)
            var calls = 0
            var last: Result? = null
            repeat(2) { attempt ->
                val response: Message = client.messages().create(base.build())
                calls++
                if (response.stopReason().orElse(null) == StopReason.REFUSAL) error("Claude declined this request")
                val text = response.content().mapNotNull { it.text().orElse(null)?.text() }.joinToString("")
                val report = validator.validate(text)
                last = Result(text, report, calls)
                if (report.ok || attempt == 1) return@withContext last!!
                // Repair turn: replay the full response (thinking included), then list the errors.
                base.addMessage(response)
                base.addUserMessage("The RoutineForge validator rejected that automation:\n" +
                    report.errors.joinToString("\n") { "- $it" } + "\nReturn the corrected automation as JSON. Keep everything that was not wrong.")
            }
            last!!
        } finally {
            client.close()
        }
    }

    private fun plain(e: JsonElement): Any? = when (e) {
        is JsonNull -> null
        is JsonObject -> e.mapValues { plain(it.value) }
        is JsonArray -> e.map { plain(it) }
        is JsonPrimitive -> if (e.isString) e.content else e.booleanOrNull ?: e.longOrNull ?: e.content.toDouble()
    }

    companion object {
        const val MODEL = "claude-opus-5-5"
        const val FALLBACK_BETA = "server-side-fallback-2026-07-01"
    }
}
