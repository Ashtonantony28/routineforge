package io.routineforge.engine

import java.io.ByteArrayOutputStream
import java.util.Base64
import java.util.zip.Deflater
import java.util.zip.Inflater

/** Share-link codec, byte-compatible with `routineforge.pack` (ADR 0005): base64url(raw DEFLATE(JSON)). */
object Pack {
    private const val MAX_INFLATED = 1 shl 20  // 1 MiB: a bundle of 100 automations is ~60 KB

    fun decode(payload: String): String {
        val raw = Base64.getUrlDecoder().decode(payload.trim())
        val inflater = Inflater(true)
        inflater.setInput(raw)
        val out = ByteArrayOutputStream()
        val buf = ByteArray(8192)
        while (!inflater.finished()) {
            val n = inflater.inflate(buf)
            if (n == 0 && (inflater.needsInput() || inflater.needsDictionary())) break
            out.write(buf, 0, n)
            require(out.size() <= MAX_INFLATED) { "payload too large" }
        }
        inflater.end()
        return out.toString(Charsets.UTF_8)
    }

    fun encode(json: String): String {
        val deflater = Deflater(9, true)
        deflater.setInput(json.toByteArray(Charsets.UTF_8))
        deflater.finish()
        val out = ByteArrayOutputStream()
        val buf = ByteArray(8192)
        while (!deflater.finished()) out.write(buf, 0, deflater.deflate(buf))
        deflater.end()
        return Base64.getUrlEncoder().withoutPadding().encodeToString(out.toByteArray())
    }

    /** Accepts `routineforge://import?d=...`, a gallery `https://.../i/#...` link, or a bare payload. */
    fun payloadFrom(link: String): String = when {
        "d=" in link -> link.substringAfter("d=").substringBefore('&')
        '#' in link -> link.substringAfter('#')
        else -> link
    }
}
