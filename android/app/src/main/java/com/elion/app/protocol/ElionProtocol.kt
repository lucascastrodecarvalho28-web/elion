package com.elion.app.protocol

import java.security.MessageDigest

/**
 * Protocolo elion-v1 puro: sem APIs do Android e sem dependências externas.
 * Os campos recebidos do servidor são validados antes de qualquer uso.
 */
object ElionProtocol {
    const val PROTOCOL_VERSION = "elion-v1"
    const val MAX_SIGNATURE_HEX_LENGTH = 144
    const val MIN_DER_SIGNATURE_BYTES = 8
    const val MAX_DER_SIGNATURE_BYTES = 72

    private val uuidPattern = Regex(
        "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    private val noncePattern = Regex("^[0-9a-f]{64}$")
    private val hexPattern = Regex("^[0-9a-f]+$")
    private val hexChars = "0123456789abcdef"

    fun hexLower(bytes: ByteArray): String {
        val out = StringBuilder(bytes.size * 2)
        for (byte in bytes) {
            val value = byte.toInt() and 0xff
            out.append(hexChars[value ushr 4])
            out.append(hexChars[value and 0x0f])
        }
        return out.toString()
    }

    fun sha256Hex(body: ByteArray): String =
        hexLower(MessageDigest.getInstance("SHA-256").digest(body))

    fun isValidDeviceId(value: String?): Boolean =
        value != null && uuidPattern.matches(value)

    fun isValidNonce(value: String?): Boolean =
        value != null && noncePattern.matches(value)

    fun isValidSignatureHex(value: String?): Boolean {
        if (value == null || value.isEmpty()) return false
        if (value.length % 2 != 0 || value.length > MAX_SIGNATURE_HEX_LENGTH) return false
        if (!hexPattern.matches(value)) return false
        val bytes = hexToBytes(value) ?: return false
        return isValidDerSignature(bytes)
    }

    fun isValidDerSignature(data: ByteArray): Boolean {
        if (data.size < MIN_DER_SIGNATURE_BYTES || data.size > MAX_DER_SIGNATURE_BYTES) return false
        if (data[0] != 0x30.toByte()) return false
        val sequence = readDerLength(data, 1) ?: return false
        var pos = sequence.second
        if (pos + sequence.first != data.size) return false
        val end = pos + sequence.first
        repeat(2) {
            if (pos >= end || data[pos] != 0x02.toByte()) return false
            val integerLength = readDerLength(data, pos + 1) ?: return false
            pos = integerLength.second
            val length = integerLength.first
            if (length < 1 || pos + length > end) return false
            val first = data[pos].toInt() and 0xff
            if (first and 0x80 != 0) return false
            if (length > 1 && first == 0) {
                val second = data[pos + 1].toInt() and 0x80
                if (second == 0) return false
            }
            pos += length
        }
        return pos == end
    }

    fun signedMessage(
        deviceId: String,
        nonceHex: String,
        purpose: String,
        method: String,
        path: String,
        body: ByteArray,
    ): ByteArray {
        require(isValidDeviceId(deviceId)) { "device_id inválido" }
        require(isValidNonce(nonceHex)) { "challenge inválido" }
        val fields = listOf(
            PROTOCOL_VERSION,
            deviceId,
            nonceHex,
            purpose,
            method,
            path,
            sha256Hex(body),
        )
        return fields.joinToString(separator = ",", prefix = "[", postfix = "]") {
            "\"" + escapeJson(it) + "\""
        }.toByteArray(Charsets.UTF_8)
    }

    fun validateChallengeResponse(status: Int, body: String): ElionOutcome<AuthChallenge> {
        if (status != 200) return elionFailure(errorForStatus(status))
        val values = parseFlatJsonObject(body) ?: return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        if (!hasOnlyKeys(values, setOf("device_id", "challenge", "expires_in"))) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val deviceId = (values["device_id"] as? JsonValue.Str)?.value
        val nonce = (values["challenge"] as? JsonValue.Str)?.value
        val expiresIn = (values["expires_in"] as? JsonValue.Number)?.value
        if (!isValidDeviceId(deviceId) || !isValidNonce(nonce)) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        if (expiresIn == null || expiresIn <= 0) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        return ElionOutcome.Success(
            AuthChallenge(deviceId = deviceId!!, nonceHex = nonce!!, expiresInSeconds = expiresIn)
        )
    }

    fun validatePairResponse(status: Int, body: String): ElionOutcome<PairingSuccess> {
        if (status != 201) return elionFailure(errorForStatus(status))
        val values = parseFlatJsonObject(body) ?: return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        if (!hasOnlyKeys(values, setOf("paired", "device_id"))) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val paired = (values["paired"] as? JsonValue.Bool)?.value
        val deviceId = (values["device_id"] as? JsonValue.Str)?.value
        if (paired != true || !isValidDeviceId(deviceId)) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        return ElionOutcome.Success(PairingSuccess(deviceId = deviceId!!))
    }

    fun validateChatResponse(status: Int, body: String): ElionOutcome<ChatReply> {
        if (status != 200) return elionFailure(errorForStatus(status))
        val values = parseFlatJsonObject(body) ?: return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        if (!hasOnlyKeys(values, setOf("response"))) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val response = (values["response"] as? JsonValue.Str)?.value
        if (response == null || response.isBlank()) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        return ElionOutcome.Success(ChatReply(text = response))
    }

    private fun hasOnlyKeys(values: Map<String, JsonValue>, allowed: Set<String>): Boolean =
        values.keys.all { it in allowed }

    fun errorForStatus(status: Int): ElionErrorKind = when (status) {
        400, 422 -> ElionErrorKind.INVALID_REQUEST
        401 -> ElionErrorKind.UNAUTHORIZED
        409 -> ElionErrorKind.CONFLICT
        429 -> ElionErrorKind.RATE_LIMITED
        413 -> ElionErrorKind.PAYLOAD_TOO_LARGE
        502 -> ElionErrorKind.PROVIDER_UNAVAILABLE
        503 -> ElionErrorKind.SERVICE_UNAVAILABLE
        in 500..599 -> ElionErrorKind.SERVER_ERROR
        else -> ElionErrorKind.INVALID_RESPONSE
    }

    private fun readDerLength(data: ByteArray, start: Int): Pair<Int, Int>? {
        if (start >= data.size) return null
        val first = data[start].toInt() and 0xff
        if (first < 0x80) return Pair(first, start + 1)
        if (first == 0x80) return null
        val count = first and 0x7f
        if (count == 0 || count > 2 || start + 1 + count > data.size) return null
        val firstByte = data[start + 1].toInt() and 0xff
        if (firstByte == 0) return null
        var length = 0
        for (index in 0 until count) {
            length = (length shl 8) or (data[start + 1 + index].toInt() and 0xff)
        }
        if (length < 0x80) return null
        return Pair(length, start + 1 + count)
    }

    private fun hexToBytes(value: String): ByteArray? {
        if (value.length % 2 != 0) return null
        val out = ByteArray(value.length / 2)
        for (index in out.indices) {
            val high = Character.digit(value[index * 2], 16)
            val low = Character.digit(value[index * 2 + 1], 16)
            if (high < 0 || low < 0) return null
            out[index] = ((high shl 4) or low).toByte()
        }
        return out
    }

    private fun escapeJson(value: String): String {
        val out = StringBuilder(value.length)
        for (char in value) {
            when (char) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                else -> {
                    if (char.code < 0x20) {
                        out.append("\\u")
                        out.append(char.code.toString(16).padStart(4, '0'))
                    } else {
                        out.append(char)
                    }
                }
            }
        }
        return out.toString()
    }

    private sealed interface JsonValue {
        data class Str(val value: String) : JsonValue
        data class Bool(val value: Boolean) : JsonValue
        data class Number(val value: Int) : JsonValue
        data object Null : JsonValue
    }

    private class JsonParser(private val text: String) {
        private var index = 0

        fun parse(): Map<String, JsonValue>? {
            skipWhitespace()
            if (!consume('{')) return null
            skipWhitespace()
            val values = LinkedHashMap<String, JsonValue>()
            if (peek() == '}') {
                index++
                skipWhitespace()
                return if (index == text.length) values else null
            }
            while (true) {
                skipWhitespace()
                val key = parseString() ?: return null
                if (values.containsKey(key)) return null
                skipWhitespace()
                if (!consume(':')) return null
                skipWhitespace()
                val value = parseValue() ?: return null
                values[key] = value
                skipWhitespace()
                when (peek()) {
                    ',' -> index++
                    '}' -> {
                        index++
                        skipWhitespace()
                        return if (index == text.length) values else null
                    }
                    else -> return null
                }
            }
        }

        private fun parseValue(): JsonValue? {
            val first = peek() ?: return null
            return when {
                first == '"' -> parseString()?.let { JsonValue.Str(it) }
                first == 't' -> if (text.startsWith("true", index)) {
                    index += 4
                    JsonValue.Bool(true)
                } else {
                    null
                }
                first == 'f' -> if (text.startsWith("false", index)) {
                    index += 5
                    JsonValue.Bool(false)
                } else {
                    null
                }
                first == 'n' -> if (text.startsWith("null", index)) {
                    index += 4
                    JsonValue.Null
                } else {
                    null
                }
                first == '-' || first in '0'..'9' -> parseNumber()
                else -> null
            }
        }

        private fun parseNumber(): JsonValue? {
            val start = index
            if (peek() == '-') index++
            val digitsStart = index
            while (true) {
                val current = peek()
                if (current != null && current in '0'..'9') index++ else break
            }
            if (index == digitsStart) return null
            if (index - digitsStart > 1 && text[digitsStart] == '0') return null
            val raw = text.substring(start, index)
            val number = raw.toIntOrNull() ?: return null
            return JsonValue.Number(number)
        }

        private fun parseString(): String? {
            if (!consume('"')) return null
            val out = StringBuilder()
            while (index < text.length) {
                val char = text[index++]
                when {
                    char == '"' -> return out.toString()
                    char.code < 0x20 -> return null
                    char == '\\' -> {
                        if (index >= text.length) return null
                        when (val escaped = text[index++]) {
                            '"' -> out.append('"')
                            '\\' -> out.append('\\')
                            '/' -> out.append('/')
                            'b' -> out.append('\b')
                            'f' -> out.append('\u000C')
                            'n' -> out.append('\n')
                            'r' -> out.append('\r')
                            't' -> out.append('\t')
                            'u' -> {
                                if (index + 4 > text.length) return null
                                val hex = text.substring(index, index + 4)
                                if (!Regex("^[0-9a-fA-F]{4}$").matches(hex)) return null
                                out.append(hex.toInt(16).toChar())
                                index += 4
                            }
                            else -> return null
                        }
                    }
                    else -> out.append(char)
                }
            }
            return null
        }

        private fun skipWhitespace() {
            while (index < text.length && text[index] in " \t\r\n") index++
        }

        private fun peek(): Char? = if (index < text.length) text[index] else null

        private fun consume(expected: Char): Boolean {
            if (peek() == expected) {
                index++
                return true
            }
            return false
        }
    }

    private fun parseFlatJsonObject(text: String): Map<String, JsonValue>? =
        JsonParser(text).parse()
}
