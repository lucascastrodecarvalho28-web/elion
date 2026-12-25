package com.elion.app.network

import com.elion.app.protocol.AuthChallenge
import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.ElionProtocol
import com.elion.app.protocol.PairingSuccess
import com.elion.app.protocol.elionFailure
import com.elion.app.security.ElionSigner
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URL

/**
 * Cliente HTTP da ponte elion-v1. Fala somente com 127.0.0.1, envia os bytes exatos
 * assinados e não registra chave, código, nonce, assinatura nem corpo em log.
 * As chamadas são síncronas e devem rodar fora da thread principal.
 */
class ElionHttpClient(
    baseUrl: String = DEFAULT_BASE_URL,
    private val signer: ElionSigner,
) : ElionPairingApi, ElionChatApi {
    private val baseUrl: String = normalizeBaseUrl(baseUrl)

    fun health(): ElionOutcome<Unit> {
        val response = execute("GET", "/health", emptyMap(), null) ?: return localFailure()
        if (response.status != 200) return elionFailure(ElionProtocol.errorForStatus(response.status))
        if (response.body != "{\"status\":\"ok\"}") {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        return ElionOutcome.Success(Unit)
    }

    override fun requestChallengeForPair(): ElionOutcome<AuthChallenge> {
        val publicKey = publicKeyHex() ?: return localFailure()
        val body = "{\"purpose\":\"pair\",\"public_key\":\"$publicKey\"}"
        return requestChallenge(body)
    }

    fun requestChallengeForAuth(deviceId: String): ElionOutcome<AuthChallenge> {
        if (!ElionProtocol.isValidDeviceId(deviceId)) {
            return elionFailure(ElionErrorKind.INVALID_REQUEST)
        }
        val body = "{\"purpose\":\"authenticate\",\"device_id\":\"$deviceId\"}"
        return requestChallenge(body)
    }

    override fun pair(code: String, challenge: AuthChallenge): ElionOutcome<PairingSuccess> {
        if (!ElionProtocol.isValidDeviceId(challenge.deviceId)) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val publicKey = publicKeyHex() ?: return localFailure()
        val body = code.toByteArray(Charsets.UTF_8)
        if (body.isEmpty() || body.size > MAX_REQUEST_BODY_BYTES) {
            return elionFailure(ElionErrorKind.INVALID_REQUEST)
        }
        val proof = proofHeaders(
            deviceId = challenge.deviceId,
            challenge = challenge,
            purpose = "pair",
            method = "POST",
            path = "/auth/pair",
            body = body,
        ) ?: return localFailure()
        val headers = proof + mapOf(
            "Content-Type" to "text/plain; charset=utf-8",
            "X-Elion-Public-Key" to publicKey,
        )
        val response = execute("POST", "/auth/pair", headers, body) ?: return localFailure()
        return when (val outcome = ElionProtocol.validatePairResponse(response.status, response.body)) {
            is ElionOutcome.Success -> if (outcome.value.deviceId == challenge.deviceId) {
                outcome
            } else {
                elionFailure(ElionErrorKind.INVALID_RESPONSE)
            }
            is ElionOutcome.Failure -> outcome
        }
    }

    fun check(deviceId: String): ElionOutcome<Unit> {
        if (!ElionProtocol.isValidDeviceId(deviceId)) {
            return elionFailure(ElionErrorKind.INVALID_REQUEST)
        }
        val challenge = when (val outcome = requestChallengeForAuth(deviceId)) {
            is ElionOutcome.Success -> outcome.value
            is ElionOutcome.Failure -> return outcome
        }
        if (challenge.deviceId != deviceId) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val body = ByteArray(0)
        val headers = proofHeaders(
            deviceId = deviceId,
            challenge = challenge,
            purpose = "authenticate",
            method = "POST",
            path = "/auth/check",
            body = body,
        ) ?: return localFailure()
        val response = execute("POST", "/auth/check", headers, body) ?: return localFailure()
        if (response.status != 200) return elionFailure(ElionProtocol.errorForStatus(response.status))
        if (response.body != "{\"authenticated\":true}") {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        return ElionOutcome.Success(Unit)
    }

    override fun chat(deviceId: String, requestId: String, message: String): ElionOutcome<ChatReply> {
        if (!ElionProtocol.isValidDeviceId(deviceId) || !ElionProtocol.isValidDeviceId(requestId)) {
            return elionFailure(ElionErrorKind.INVALID_REQUEST)
        }
        val characterCount = message.codePointCount(0, message.length)
        if (characterCount == 0 || characterCount > MAX_MESSAGE_LENGTH) {
            return elionFailure(ElionErrorKind.INVALID_REQUEST)
        }
        val body = "{\"request_id\":\"$requestId\",\"message\":\"${escapeJson(message)}\"}"
            .toByteArray(Charsets.UTF_8)
        if (body.size > MAX_REQUEST_BODY_BYTES) {
            return elionFailure(ElionErrorKind.PAYLOAD_TOO_LARGE)
        }
        val challenge = when (val outcome = requestChallengeForAuth(deviceId)) {
            is ElionOutcome.Success -> outcome.value
            is ElionOutcome.Failure -> return outcome
        }
        if (challenge.deviceId != deviceId) {
            return elionFailure(ElionErrorKind.INVALID_RESPONSE)
        }
        val proof = proofHeaders(
            deviceId = deviceId,
            challenge = challenge,
            purpose = "authenticate",
            method = "POST",
            path = "/chat",
            body = body,
        ) ?: return localFailure()
        val headers = proof + mapOf("Content-Type" to "application/json; charset=utf-8")
        val response = execute("POST", "/chat", headers, body) ?: return localFailure()
        return ElionProtocol.validateChatResponse(response.status, response.body)
    }

    private fun requestChallenge(jsonBody: String): ElionOutcome<AuthChallenge> {
        val bytes = jsonBody.toByteArray(Charsets.UTF_8)
        val response = execute(
            "POST",
            "/auth/challenge",
            mapOf("Content-Type" to "application/json; charset=utf-8"),
            bytes,
        ) ?: return localFailure()
        return ElionProtocol.validateChallengeResponse(response.status, response.body)
    }

    private fun publicKeyHex(): String? = try {
        val publicKey = signer.publicKeyUncompressedHex()
        if (publicKeyPattern.matches(publicKey)) publicKey else null
    } catch (_: Exception) {
        null
    }

    private fun proofHeaders(
        deviceId: String,
        challenge: AuthChallenge,
        purpose: String,
        method: String,
        path: String,
        body: ByteArray,
    ): Map<String, String>? = try {
        val message = ElionProtocol.signedMessage(
            deviceId = deviceId,
            nonceHex = challenge.nonceHex,
            purpose = purpose,
            method = method,
            path = path,
            body = body,
        )
        val signature = signer.signDer(message)
        if (!ElionProtocol.isValidDerSignature(signature)) {
            null
        } else {
            mapOf(
                "X-Elion-Device-Id" to deviceId,
                "X-Elion-Challenge" to challenge.nonceHex,
                "X-Elion-Signature" to ElionProtocol.hexLower(signature),
            )
        }
    } catch (_: Exception) {
        null
    }

    private fun execute(
        method: String,
        path: String,
        headers: Map<String, String>,
        body: ByteArray?,
    ): HttpResponse? {
        if (body != null && body.size > MAX_REQUEST_BODY_BYTES) return null
        var connection: HttpURLConnection? = null
        var status = -1
        var responseBytes: ByteArray? = null
        try {
            val conn = URL(baseUrl + path).openConnection(Proxy.NO_PROXY) as HttpURLConnection
            connection = conn
            conn.requestMethod = method
            conn.connectTimeout = CONNECT_TIMEOUT_MS
            conn.readTimeout = READ_TIMEOUT_MS
            conn.useCaches = false
            conn.instanceFollowRedirects = false
            conn.setRequestProperty("Accept", "application/json")
            for ((name, value) in headers) conn.setRequestProperty(name, value)
            if (body != null) {
                conn.doOutput = true
                conn.setFixedLengthStreamingMode(body.size)
                conn.outputStream.use { it.write(body) }
            }
            status = conn.responseCode
            val stream: InputStream? = if (status in 200..299) conn.inputStream else conn.errorStream
            responseBytes = if (stream == null) ByteArray(0) else stream.use { readBounded(it) }
        } catch (_: IOException) {
            return null
        } catch (_: RuntimeException) {
            return null
        } finally {
            connection?.disconnect()
        }
        val bytes = responseBytes ?: return null
        return HttpResponse(status, String(bytes, Charsets.UTF_8))
    }

    private fun readBounded(input: InputStream): ByteArray? {
        val out = ByteArrayOutputStream()
        val buffer = ByteArray(4096)
        while (true) {
            val read = input.read(buffer)
            if (read < 0) break
            if (out.size() + read > MAX_RESPONSE_BODY_BYTES) return null
            out.write(buffer, 0, read)
        }
        return out.toByteArray()
    }

    private fun localFailure(): ElionOutcome.Failure =
        elionFailure(ElionErrorKind.SERVICE_UNAVAILABLE)

    private data class HttpResponse(val status: Int, val body: String)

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

    companion object {
        const val DEFAULT_BASE_URL = "http://127.0.0.1:8000"
        const val MAX_REQUEST_BODY_BYTES = 8192
        const val MAX_RESPONSE_BODY_BYTES = 65536
        const val MAX_MESSAGE_LENGTH = 4000

        private const val CONNECT_TIMEOUT_MS = 5_000
        private const val READ_TIMEOUT_MS = 30_000
        private val basePattern = Regex("^http://127\\.0\\.0\\.1:([0-9]{1,5})$")
        private val publicKeyPattern = Regex("^04[0-9a-f]{128}$")

        private fun normalizeBaseUrl(raw: String): String {
            val value = raw.trim()
            val match = basePattern.matchEntire(value)
                ?: throw IllegalArgumentException("baseUrl deve usar http://127.0.0.1:<porta>")
            val port = match.groupValues[1].toIntOrNull()
                ?: throw IllegalArgumentException("porta inválida")
            require(port in 1..65535) { "porta inválida" }
            return value
        }
    }
}
