package com.elion.app.protocol

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.spec.ECGenParameterSpec

class ElionProtocolTest {
    private val deviceId = "11111111-1111-4111-8111-111111111111"
    private val nonce = "0123456789abcdef".repeat(4)
    private val marker = "B2_MARKER_SECRETO"

    @Test
    fun `vetor A6 de pareamento produz a mensagem assinada exata`() {
        val body = "AAAA-AAAA-AAAA-AAAA".toByteArray(Charsets.UTF_8)
        assertEquals(
            "6ee76bbff03584f5f7d3571218457a1435a0f069e21be5b576e0b8d8a506602e",
            ElionProtocol.sha256Hex(body),
        )
        val expected = "[\"elion-v1\",\"$deviceId\",\"$nonce\",\"pair\",\"POST\",\"/auth/pair\"," +
            "\"6ee76bbff03584f5f7d3571218457a1435a0f069e21be5b576e0b8d8a506602e\"]"
        assertEquals(
            expected,
            ElionProtocol.signedMessage(deviceId, nonce, "pair", "POST", "/auth/pair", body)
                .toString(Charsets.UTF_8),
        )
    }

    @Test
    fun `vetor A6 de chat usa os bytes exatos do corpo com UTF-8`() {
        val body = "{\"request_id\":\"11111111-1111-4111-8111-222222222222\",\"message\":\"Olá\"}"
            .toByteArray(Charsets.UTF_8)
        assertEquals(
            "0d4471fdee01c72d20938da14dc257b36e80d8f3f58ceebcfc08ef3dc3879776",
            ElionProtocol.sha256Hex(body),
        )
        val expected = "[\"elion-v1\",\"$deviceId\",\"$nonce\",\"authenticate\",\"POST\",\"/chat\"," +
            "\"0d4471fdee01c72d20938da14dc257b36e80d8f3f58ceebcfc08ef3dc3879776\"]"
        assertEquals(
            expected,
            ElionProtocol.signedMessage(deviceId, nonce, "authenticate", "POST", "/chat", body)
                .toString(Charsets.UTF_8),
        )
    }

    @Test
    fun `hex e sha256 seguem vetores conhecidos`() {
        assertEquals("00ff1080", ElionProtocol.hexLower(byteArrayOf(0, -1, 0x10, -128)))
        assertEquals(
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            ElionProtocol.sha256Hex(ByteArray(0)),
        )
    }

    @Test
    fun `device id e nonce validam formato estrito`() {
        val hexDeviceId = "abcdef01-2345-4678-9abc-def012345678"
        val upperHexDeviceId = "ABCDEF01-2345-4678-9ABC-DEF012345678"
        assertTrue(ElionProtocol.isValidDeviceId(deviceId))
        assertTrue(ElionProtocol.isValidDeviceId(hexDeviceId))
        assertFalse(ElionProtocol.isValidDeviceId(upperHexDeviceId))
        assertFalse(ElionProtocol.isValidDeviceId(upperHexDeviceId.lowercase().replace('a', 'A')))
        assertFalse(ElionProtocol.isValidDeviceId("$deviceId "))
        assertFalse(ElionProtocol.isValidDeviceId(marker))
        assertFalse(ElionProtocol.isValidDeviceId(null))

        assertTrue(ElionProtocol.isValidNonce(nonce))
        assertFalse(ElionProtocol.isValidNonce(nonce.dropLast(1)))
        assertFalse(ElionProtocol.isValidNonce("$nonce\n"))
        assertFalse(ElionProtocol.isValidNonce(nonce.uppercase()))
        assertFalse(ElionProtocol.isValidNonce(null))
    }

    @Test
    fun `vetor A6 de assinatura DER e aceito e variacoes invalidas sao recusadas`() {
        val der = "3045022052853613bf67183d59cd92af555dcac495b506c810e5bf171ffce30912e62a8002" +
            "2100aa9ef1fb49de3ab387b9fa991b40f093523f471302ad2b5d3b8325077fe72d64"
        assertTrue(ElionProtocol.isValidSignatureHex(der))
        assertFalse(ElionProtocol.isValidSignatureHex(der.dropLast(2)))
        assertFalse(ElionProtocol.isValidSignatureHex(der + "00"))
        assertFalse(ElionProtocol.isValidSignatureHex("30" + marker))
        assertFalse(ElionProtocol.isValidSignatureHex(marker))
        assertFalse(ElionProtocol.isValidSignatureHex(der.uppercase()))
        assertFalse(ElionProtocol.isValidSignatureHex(null))
        assertFalse(ElionProtocol.isValidDerSignature(ByteArray(0)))
    }

    @Test
    fun `assinaturas DER validas de comprimentos variados sao aceitas`() {
        val keyPair = KeyPairGenerator.getInstance("EC").apply {
            initialize(ECGenParameterSpec("secp256r1"))
        }.generateKeyPair()
        val lengths = mutableSetOf<Int>()
        repeat(400) { index ->
            val signer = Signature.getInstance("SHA256withECDSA")
            signer.initSign(keyPair.private)
            signer.update("elion-v1:$index".toByteArray(Charsets.UTF_8))
            val signature = signer.sign()
            val hex = ElionProtocol.hexLower(signature)
            assertTrue("DER rejeitada no índice $index", ElionProtocol.isValidSignatureHex(hex))
            lengths.add(signature.size)
        }
        assertTrue("esperados comprimentos variados, obtidos: $lengths", lengths.size >= 2)
        assertTrue(lengths.all { it in 8..72 })
    }

    @Test
    fun `respostas validas de challenge pair e chat sao aceitas`() {
        val challenge = ElionProtocol.validateChallengeResponse(
            200,
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":60}",
        )
        assertTrue(challenge is ElionOutcome.Success)
        val parsedChallenge = (challenge as ElionOutcome.Success).value
        assertEquals(deviceId, parsedChallenge.deviceId)
        assertEquals(nonce, parsedChallenge.nonceHex)
        assertEquals(60, parsedChallenge.expiresInSeconds)

        val pair = ElionProtocol.validatePairResponse(
            201,
            "{\"paired\":true,\"device_id\":\"$deviceId\"}",
        )
        assertTrue(pair is ElionOutcome.Success)
        assertEquals(deviceId, (pair as ElionOutcome.Success).value.deviceId)

        val chat = ElionProtocol.validateChatResponse(
            200,
            "{\"response\":\"Resposta simulada: Olá\"}",
        )
        assertTrue(chat is ElionOutcome.Success)
        assertEquals("Resposta simulada: Olá", (chat as ElionOutcome.Success).value.text)
    }

    @Test
    fun `respostas malformadas falham com mensagem generica sem o marcador`() {
        val invalidChallengeBodies = listOf(
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$marker\",\"expires_in\":60}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\\n\",\"expires_in\":60}",
            "{\"device_id\":\"$marker\",\"challenge\":\"$nonce\",\"expires_in\":60}",
            "{\"device_id\":$marker}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":60,\"extra\":1}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\"}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":0}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":-1}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":\"60\"}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":true}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":60.5}",
            "{\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":60}x",
            "{\"device_id\":\"$deviceId\",\"device_id\":\"$deviceId\",\"challenge\":\"$nonce\",\"expires_in\":60}",
            marker,
        )
        for (body in invalidChallengeBodies) {
            val outcome = ElionProtocol.validateChallengeResponse(200, body)
            assertTrue("corpo deveria falhar: $body", outcome is ElionOutcome.Failure)
            val failure = outcome as ElionOutcome.Failure
            assertEquals(ElionErrorKind.INVALID_RESPONSE, failure.kind)
            assertFalse(failure.message.contains(marker))
        }

        val invalidPairBodies = listOf(
            "{\"paired\":false,\"device_id\":\"$deviceId\"}",
            "{\"paired\":true,\"device_id\":\"$deviceId\",\"extra\":1}",
            "{\"paired\":true,\"device_id\":\"$marker\"}",
            "{\"paired\":\"true\",\"device_id\":\"$deviceId\"}",
        )
        for (body in invalidPairBodies) {
            val invalidPair = ElionProtocol.validatePairResponse(201, body)
            assertTrue("corpo deveria falhar: $body", invalidPair is ElionOutcome.Failure)
            assertFalse((invalidPair as ElionOutcome.Failure).message.contains(marker))
        }

        val invalidChatBodies = listOf(
            "{\"response\":\"$marker",
            "{\"response\":\"ok\",\"extra\":1}",
            "{\"response\":\"ok\",\"response\":\"ok\"}",
            "{\"response\":\"   \"}",
            "{\"response\":1}",
        )
        for (body in invalidChatBodies) {
            val invalidChat = ElionProtocol.validateChatResponse(200, body)
            assertTrue("corpo deveria falhar: $body", invalidChat is ElionOutcome.Failure)
            assertEquals(ElionErrorKind.INVALID_RESPONSE, (invalidChat as ElionOutcome.Failure).kind)
            assertFalse(invalidChat.message.contains(marker))
        }
    }

    @Test
    fun `erros HTTP viram categorias e mensagens genericas`() {
        val cases = mapOf(
            400 to ElionErrorKind.INVALID_REQUEST,
            401 to ElionErrorKind.UNAUTHORIZED,
            409 to ElionErrorKind.CONFLICT,
            413 to ElionErrorKind.PAYLOAD_TOO_LARGE,
            422 to ElionErrorKind.INVALID_REQUEST,
            429 to ElionErrorKind.RATE_LIMITED,
            502 to ElionErrorKind.PROVIDER_UNAVAILABLE,
            503 to ElionErrorKind.SERVICE_UNAVAILABLE,
            500 to ElionErrorKind.SERVER_ERROR,
        )
        for ((status, kind) in cases) {
            val outcome = ElionProtocol.validateChatResponse(status, "{\"detail\":\"$marker\"}")
            assertTrue(outcome is ElionOutcome.Failure)
            val failure = outcome as ElionOutcome.Failure
            assertEquals(kind, failure.kind)
            assertEquals(genericMessage(kind), failure.message)
            assertFalse(failure.message.contains(marker))
        }
        val tooLarge = ElionProtocol.validateChatResponse(413, "{\"detail\":\"$marker\"}")
        assertTrue(tooLarge is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.PAYLOAD_TOO_LARGE, (tooLarge as ElionOutcome.Failure).kind)
        assertEquals("Mensagem muito grande.", tooLarge.message)
        assertFalse(tooLarge.message.contains(marker))
    }

    @Test
    fun `parser aceita escapes basicos e recusa caracteres de controle crus`() {
        val escaped = ElionProtocol.validateChatResponse(
            200,
            "{\"response\":\"Ol\\u00e1 \\\"Elion\\\"\\nlinha 2\"}",
        )
        assertTrue(escaped is ElionOutcome.Success)
        assertEquals("Olá \"Elion\"\nlinha 2", (escaped as ElionOutcome.Success).value.text)

        val rawControl = ElionProtocol.validateChatResponse(200, "{\"response\":\"a\nb\"}")
        assertTrue(rawControl is ElionOutcome.Failure)
    }
}
