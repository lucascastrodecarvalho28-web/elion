package com.elion.app.network

import android.content.SharedPreferences
import com.elion.app.data.DeviceIdStore
import com.elion.app.data.InvalidationPersistenceResult
import com.elion.app.protocol.AuthChallenge
import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.ElionProtocol
import com.elion.app.protocol.PairingSuccess
import com.elion.app.protocol.genericMessage
import com.elion.app.security.ElionSigner
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.math.BigInteger
import java.net.InetAddress
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.ProxySelector
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketAddress
import java.net.URI
import java.security.KeyPairGenerator
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec

class ElionHttpClientTest {
    private val deviceId = "11111111-1111-4111-8111-111111111111"
    private val otherDeviceId = "33333333-3333-4333-8333-333333333333"
    private val requestId = "11111111-1111-4111-8111-222222222222"
    private val nonce = "0123456789abcdef".repeat(4)
    private val nonce2 = "fedcba9876543210".repeat(4)
    private val marker = "B3_MARKER_SECRETO"

    private lateinit var server: MiniHttpServer
    private lateinit var baseUrl: String
    private lateinit var signer: FakeSigner
    private lateinit var client: ElionHttpClient
    private val requests = mutableListOf<RecordedRequest>()
    private var responder: (RecordedRequest) -> Response = { Response(500, "{}") }

    @Before
    fun setUp() {
        requests.clear()
        server = MiniHttpServer { request ->
            requests.add(request)
            responder(request)
        }
        server.start()
        baseUrl = "http://127.0.0.1:${server.port}"
        signer = FakeSigner()
        client = ElionHttpClient(baseUrl, signer)
    }

    @After
    fun tearDown() {
        server.stop()
    }

    private fun challengeResponse(device: String = deviceId, challenge: String = nonce) =
        Response(200, "{\"device_id\":\"$device\",\"challenge\":\"$challenge\",\"expires_in\":60}")

    @Test
    fun `health aceita somente resposta estrita`() {
        responder = { Response(200, "{\"status\":\"ok\"}") }
        val ok = client.health()
        assertTrue(ok is ElionOutcome.Success)
        assertEquals("GET", requests[0].method)
        assertEquals("/health", requests[0].path)
        assertEquals(0, requests[0].body.size)

        responder = { Response(200, "{\"status\":\"ok\",\"extra\":1}") }
        val invalid = client.health()
        assertTrue(invalid is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_RESPONSE, (invalid as ElionOutcome.Failure).kind)

        responder = { Response(503, "{\"detail\":\"$marker\"}") }
        val unavailable = client.health()
        assertTrue(unavailable is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.SERVICE_UNAVAILABLE, (unavailable as ElionOutcome.Failure).kind)
        assertFalse((unavailable as ElionOutcome.Failure).message.contains(marker))
    }

    @Test
    fun `pareamento envia chave publica, corpo exato e prova assinada`() {
        val code = "AAAA-AAAA-AAAA-AAAA"
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/auth/pair" -> Response(201, "{\"paired\":true,\"device_id\":\"$deviceId\"}")
                else -> Response(404, "{}")
            }
        }

        val challengeOutcome = client.requestChallengeForPair()
        assertTrue(challengeOutcome is ElionOutcome.Success)
        val challenge = (challengeOutcome as ElionOutcome.Success).value
        assertEquals(deviceId, challenge.deviceId)
        assertEquals(nonce, challenge.nonceHex)

        val pairOutcome = client.pair(code, challenge)
        assertTrue(pairOutcome is ElionOutcome.Success)
        assertEquals(deviceId, (pairOutcome as ElionOutcome.Success).value.deviceId)

        assertEquals(2, requests.size)
        val challengeReq = requests[0]
        val publicKey = signer.publicKeyUncompressedHex()
        assertEquals("POST", challengeReq.method)
        assertEquals("/auth/challenge", challengeReq.path)
        assertEquals(
            "{\"purpose\":\"pair\",\"public_key\":\"$publicKey\"}",
            String(challengeReq.body, Charsets.UTF_8),
        )
        assertTrue(publicKey.matches(Regex("^04[0-9a-f]{128}$")))

        val pairReq = requests[1]
        assertEquals("POST", pairReq.method)
        assertEquals("/auth/pair", pairReq.path)
        assertEquals(code, String(pairReq.body, Charsets.UTF_8))
        assertEquals(deviceId, pairReq.header("X-Elion-Device-Id"))
        assertEquals(nonce, pairReq.header("X-Elion-Challenge"))
        assertEquals(publicKey, pairReq.header("X-Elion-Public-Key"))
        val message = ElionProtocol.signedMessage(
            deviceId,
            nonce,
            "pair",
            "POST",
            "/auth/pair",
            pairReq.body,
        )
        val signature = pairReq.header("X-Elion-Signature")
        assertNotNull(signature)
        assertTrue(signer.verify(message, signature!!))
        assertTrue(ElionProtocol.isValidSignatureHex(signature))
    }

    @Test
    fun `pair rejeita device id diferente do desafio`() {
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/auth/pair" -> Response(
                    201,
                    "{\"paired\":true,\"device_id\":\"22222222-2222-4222-8222-222222222222\"}",
                )
                else -> Response(404, "{}")
            }
        }
        val challengeOutcome = client.requestChallengeForPair()
        assertTrue(challengeOutcome is ElionOutcome.Success)
        val challenge = (challengeOutcome as ElionOutcome.Success).value

        val pairOutcome = client.pair("AAAA-AAAA-AAAA-AAAA", challenge)
        assertTrue(pairOutcome is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_RESPONSE, (pairOutcome as ElionOutcome.Failure).kind)
        assertEquals(2, requests.size)
        assertEquals("/auth/pair", requests[1].path)
    }

    @Test
    fun `cliente ignora ProxySelector e conecta direto`() {
        val previousSelector = ProxySelector.getDefault()
        val selector = RecordingProxySelector()
        try {
            ProxySelector.setDefault(selector)
            responder = { Response(200, "{\"status\":\"ok\"}") }
            val outcome = client.health()
            assertTrue(outcome is ElionOutcome.Success)
            assertEquals(1, requests.size)
            assertEquals("GET", requests[0].method)
            assertEquals("/health", requests[0].path)
            assertTrue(
                "ProxySelector não deve ser consultado com Proxy.NO_PROXY",
                selector.requested.isEmpty(),
            )
        } finally {
            ProxySelector.setDefault(previousSelector)
        }
    }

    private class RecordingProxySelector : ProxySelector() {
        val requested = mutableListOf<URI>()

        override fun select(uri: URI?): MutableList<Proxy> {
            if (uri != null) requested.add(uri)
            return mutableListOf(Proxy(Proxy.Type.HTTP, InetSocketAddress("127.0.0.1", 1)))
        }

        override fun connectFailed(uri: URI?, sa: SocketAddress?, ioe: IOException?) = Unit
    }

    @Test
    fun `check pede desafio e assina POST auth check com corpo vazio`() {
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/auth/check" -> Response(200, "{\"authenticated\":true}")
                else -> Response(404, "{}")
            }
        }

        val outcome = client.check(deviceId)
        assertTrue(outcome is ElionOutcome.Success)
        assertEquals(2, requests.size)
        assertEquals(
            "{\"purpose\":\"authenticate\",\"device_id\":\"$deviceId\"}",
            String(requests[0].body, Charsets.UTF_8),
        )
        val checkReq = requests[1]
        assertEquals("POST", checkReq.method)
        assertEquals("/auth/check", checkReq.path)
        assertEquals(0, checkReq.body.size)
        assertEquals(deviceId, checkReq.header("X-Elion-Device-Id"))
        assertEquals(nonce, checkReq.header("X-Elion-Challenge"))
        val message = ElionProtocol.signedMessage(
            deviceId,
            nonce,
            "authenticate",
            "POST",
            "/auth/check",
            ByteArray(0),
        )
        assertTrue(signer.verify(message, checkReq.header("X-Elion-Signature")!!))
    }

    @Test
    fun `check recusa desafio com device id diferente sem chamar a rota`() {
        responder = { challengeResponse(device = "22222222-2222-4222-8222-222222222222") }
        val outcome = client.check(deviceId)
        assertTrue(outcome is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_RESPONSE, (outcome as ElionOutcome.Failure).kind)
        assertEquals(1, requests.size)
        assertEquals("/auth/challenge", requests[0].path)
    }

    @Test
    fun `chat assina os bytes exatos do corpo e devolve resposta`() {
        val message = "Olá \"Elion\"\nlinha 2"
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/chat" -> Response(200, "{\"response\":\"Resposta simulada: Olá\"}")
                else -> Response(404, "{}")
            }
        }

        val outcome = client.chat(deviceId, requestId, message)
        assertTrue(outcome is ElionOutcome.Success)
        assertEquals("Resposta simulada: Olá", (outcome as ElionOutcome.Success).value.text)
        assertEquals(2, requests.size)
        assertEquals(
            "{\"purpose\":\"authenticate\",\"device_id\":\"$deviceId\"}",
            String(requests[0].body, Charsets.UTF_8),
        )
        val chatReq = requests[1]
        assertEquals("POST", chatReq.method)
        assertEquals("/chat", chatReq.path)
        assertEquals(
            "{\"request_id\":\"$requestId\",\"message\":\"Olá \\\"Elion\\\"\\nlinha 2\"}",
            String(chatReq.body, Charsets.UTF_8),
        )
        assertEquals(deviceId, chatReq.header("X-Elion-Device-Id"))
        assertEquals(nonce, chatReq.header("X-Elion-Challenge"))
        val signed = ElionProtocol.signedMessage(
            deviceId,
            nonce,
            "authenticate",
            "POST",
            "/chat",
            chatReq.body,
        )
        assertTrue(signer.verify(signed, chatReq.header("X-Elion-Signature")!!))
    }

    @Test
    fun `reenvio idempotente usa novo desafio e nova assinatura com mesmo corpo`() {
        val message = "Mensagem repetida"
        var challengeCount = 0
        var chatCount = 0
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> {
                    challengeCount++
                    challengeResponse(challenge = if (challengeCount == 1) nonce else nonce2)
                }
                "/chat" -> {
                    chatCount++
                    if (chatCount == 1) {
                        Response(401, "{\"detail\":\"$marker\"}")
                    } else {
                        Response(200, "{\"response\":\"Resposta após reenvio\"}")
                    }
                }
                else -> Response(404, "{}")
            }
        }

        val first = client.chat(deviceId, requestId, message)
        assertTrue(first is ElionOutcome.Failure)
        val firstFailure = first as ElionOutcome.Failure
        assertEquals(ElionErrorKind.UNAUTHORIZED, firstFailure.kind)
        assertEquals(genericMessage(ElionErrorKind.UNAUTHORIZED), firstFailure.message)
        assertFalse(firstFailure.message.contains(marker))

        val second = client.chat(deviceId, requestId, message)
        assertTrue(second is ElionOutcome.Success)
        assertEquals("Resposta após reenvio", (second as ElionOutcome.Success).value.text)

        assertEquals(4, requests.size)
        val firstChat = requests[1]
        val secondChat = requests[3]
        assertTrue(firstChat.body.contentEquals(secondChat.body))
        assertEquals(requestId, requestIdOf(firstChat.body))
        assertEquals(nonce, firstChat.header("X-Elion-Challenge"))
        assertEquals(nonce2, secondChat.header("X-Elion-Challenge"))

        val firstSig = firstChat.header("X-Elion-Signature")!!
        val secondSig = secondChat.header("X-Elion-Signature")!!
        assertFalse(firstSig == secondSig)
        val firstMessage = ElionProtocol.signedMessage(
            deviceId, nonce, "authenticate", "POST", "/chat", firstChat.body,
        )
        val secondMessage = ElionProtocol.signedMessage(
            deviceId, nonce2, "authenticate", "POST", "/chat", secondChat.body,
        )
        assertTrue(signer.verify(firstMessage, firstSig))
        assertTrue(signer.verify(secondMessage, secondSig))
    }

    @Test
    fun `401 no desafio interrompe o chat sem chamar a rota`() {
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> Response(401, "{\"detail\":\"$marker\"}")
                else -> Response(404, "{}")
            }
        }

        val outcome = client.chat(deviceId, requestId, "Olá")
        assertTrue(outcome is ElionOutcome.Failure)
        val failure = outcome as ElionOutcome.Failure
        assertEquals(ElionErrorKind.UNAUTHORIZED, failure.kind)
        assertEquals(genericMessage(ElionErrorKind.UNAUTHORIZED), failure.message)
        assertFalse(failure.message.contains(marker))
        assertEquals(1, requests.size)
        assertEquals("/auth/challenge", requests[0].path)
    }

    @Test
    fun `reenvio de 502 armazenado devolve 502 com mesmo corpo e request id`() {
        val message = "Mensagem com 502"
        val nonces = listOf(nonce, nonce2, nonce, nonce2, nonce, nonce2)
        var challengeCount = 0
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> {
                    val chosen = nonces[challengeCount % nonces.size]
                    challengeCount++
                    challengeResponse(challenge = chosen)
                }
                "/chat" -> Response(502, "{\"detail\":\"$marker\"}")
                else -> Response(404, "{}")
            }
        }

        val first = client.chat(deviceId, requestId, message)
        val second = client.chat(deviceId, requestId, message)
        for (outcome in listOf(first, second)) {
            assertTrue(outcome is ElionOutcome.Failure)
            val failure = outcome as ElionOutcome.Failure
            assertEquals(ElionErrorKind.PROVIDER_UNAVAILABLE, failure.kind)
            assertEquals(genericMessage(ElionErrorKind.PROVIDER_UNAVAILABLE), failure.message)
            assertFalse(failure.message.contains(marker))
        }
        assertEquals(4, requests.size)
        val firstChat = requests[1]
        val secondChat = requests[3]
        assertEquals(requestId, requestIdOf(firstChat.body))
        assertEquals(requestId, requestIdOf(secondChat.body))
        assertTrue(firstChat.body.contentEquals(secondChat.body))
        assertEquals(nonce, firstChat.header("X-Elion-Challenge"))
        assertEquals(nonce2, secondChat.header("X-Elion-Challenge"))
        assertFalse(firstChat.header("X-Elion-Signature") == secondChat.header("X-Elion-Signature"))
    }

    @Test
    fun `erros HTTP viram categorias com mensagens estaticas sem vazamento`() {
        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/chat" -> Response(413, "{\"detail\":\"$marker\"}")
                else -> Response(404, "{}")
            }
        }
        val tooLarge = client.chat(deviceId, requestId, "ok")
        assertTrue(tooLarge is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.PAYLOAD_TOO_LARGE, (tooLarge as ElionOutcome.Failure).kind)
        assertEquals("Mensagem muito grande.", tooLarge.message)
        assertFalse(tooLarge.message.contains(marker))

        responder = { request ->
            when (request.path) {
                "/auth/challenge" -> challengeResponse()
                "/chat" -> Response(502, "{\"detail\":\"$marker\"}")
                else -> Response(404, "{}")
            }
        }
        val provider = client.chat(deviceId, requestId, "ok")
        assertTrue(provider is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.PROVIDER_UNAVAILABLE, (provider as ElionOutcome.Failure).kind)
        assertEquals(genericMessage(ElionErrorKind.PROVIDER_UNAVAILABLE), provider.message)
        assertFalse(provider.message.contains(marker))

        responder = { Response(200, "{\"device_id\":\"$deviceId\",\"challenge\":\"$marker\",\"expires_in\":60}") }
        val malformed = client.check(deviceId)
        assertTrue(malformed is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_RESPONSE, (malformed as ElionOutcome.Failure).kind)
        assertFalse((malformed as ElionOutcome.Failure).message.contains(marker))
    }

    @Test
    fun `cliente recusa qualquer base que nao seja 127_0_0_1 http`() {
        val invalidBases = listOf(
            "http://localhost:8000",
            "http://192.168.0.10:8000",
            "https://127.0.0.1:8000",
            "http://127.0.0.1:8000/extra",
            "http://127.0.0.1:8000?x=1",
            "http://127.0.0.1:99999",
            "http://127.0.0.1",
        )
        for (bad in invalidBases) {
            assertThrows(IllegalArgumentException::class.java) {
                ElionHttpClient(bad, signer)
            }
        }
    }

    @Test
    fun `corpo acima de 8 KiB e entradas invalidas falham antes da rede`() {
        val tooBigBody = "\u0001".repeat(ElionHttpClient.MAX_MESSAGE_LENGTH)
        val oversized = client.chat(deviceId, requestId, tooBigBody)
        assertTrue(oversized is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.PAYLOAD_TOO_LARGE, (oversized as ElionOutcome.Failure).kind)
        assertEquals("Mensagem muito grande.", (oversized as ElionOutcome.Failure).message)
        assertTrue(requests.isEmpty())

        val longMessage = "a".repeat(ElionHttpClient.MAX_MESSAGE_LENGTH + 1)
        val invalidMessage = client.chat(deviceId, requestId, longMessage)
        assertTrue(invalidMessage is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_REQUEST, (invalidMessage as ElionOutcome.Failure).kind)

        val emptyMessage = client.chat(deviceId, requestId, "")
        assertTrue(emptyMessage is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_REQUEST, (emptyMessage as ElionOutcome.Failure).kind)

        val badRequestId = client.chat(deviceId, marker, "ok")
        assertTrue(badRequestId is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_REQUEST, (badRequestId as ElionOutcome.Failure).kind)

        val badDeviceId = client.chat("11111111-1111-4111-8111-11111111111G", requestId, "ok")
        assertTrue(badDeviceId is ElionOutcome.Failure)
        assertEquals(ElionErrorKind.INVALID_REQUEST, (badDeviceId as ElionOutcome.Failure).kind)
        assertTrue(requests.isEmpty())
    }

    @Test
    fun `armazenamento guarda somente device id e limpa ao desvincular`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertEquals(null, store.load())

        assertTrue(store.save(deviceId))
        assertEquals(deviceId, store.load())
        assertEquals(deviceId, preferences.values["device_id"])

        assertTrue(store.clear())
        assertEquals(null, store.load())
        assertFalse(preferences.values.containsKey("device_id"))
        assertEquals(1, preferences.values.size)
        assertEquals(true, preferences.values["session_invalidated"])

        assertThrows(IllegalArgumentException::class.java) { store.save(marker) }
        preferences.values["device_id"] = marker
        assertEquals(null, store.load())
    }

    @Test
    fun `clear com sucesso persiste a marca e reinicio pede pareamento`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        assertTrue(store.clear())
        assertNull(store.load())
        assertFalse(preferences.diskSnapshot().containsKey("device_id"))
        assertEquals(true, preferences.diskSnapshot()["session_invalidated"])

        val restarted = DeviceIdStore(preferences.restart())
        assertNull(restarted.load())
    }

    @Test
    fun `clear usa o fallback da marca quando o primeiro commit falha`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        preferences.failNextCommit()

        assertTrue(store.clear())
        assertNull(store.load())
        assertEquals(true, preferences.diskSnapshot()["session_invalidated"])
        assertFalse(preferences.diskSnapshot().containsKey("device_id"))

        val restarted = DeviceIdStore(preferences.restart())
        assertNull(restarted.load())
    }

    @Test
    fun `clear com falha total bloqueia em memoria e limita o reinicio`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        preferences.failAllCommits()

        assertFalse(store.clear())
        assertNull(store.load())

        // O que estava no disco antes da falha continua la; sem escrita possivel
        // nao ha invalidacao local duravel nem garantia de outro 401.
        val restarted = DeviceIdStore(preferences.restart())
        assertEquals(deviceId, restarted.load())
    }

    @Test
    fun `save com falha mantem incerteza e tenta persistir a marca de invalidacao`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        preferences.failNextCommit()

        assertFalse(store.save(otherDeviceId))
        assertNull(store.load())
        assertEquals(true, preferences.diskSnapshot()["session_invalidated"])

        val restarted = DeviceIdStore(preferences.restart())
        assertNull(restarted.load())
    }

    @Test
    fun `clear bem sucedido nao remove a incerteza de um save que falhou`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        preferences.failNextCommit()

        assertFalse(store.save(otherDeviceId))
        assertNull(store.load())

        assertTrue(store.clear())
        // Mesmo sem a marca visível, a incerteza anterior continua bloqueando.
        preferences.values.remove("session_invalidated")
        preferences.values["device_id"] = otherDeviceId
        assertNull(store.load())

        // Só um novo save bem-sucedido limpa a incerteza.
        assertTrue(store.save(otherDeviceId))
        assertEquals(otherDeviceId, store.load())
    }

    @Test
    fun `reinicio antes da confirmacao do clear ainda le o device id antigo do disco`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        preferences.beforeCommit = {
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        val executor = Executors.newSingleThreadExecutor()
        try {
            val result = executor.submit<Boolean> { store.clear() }
            assertTrue(entered.await(5, TimeUnit.SECONDS))

            // clear() de verdade em andamento: a memória já mudou, mas o commit
            // ainda não foi confirmado no disco. Um encerramento do processo
            // aqui deixa o estado antigo persistido (janela residual de risco).
            assertFalse(preferences.values.containsKey("device_id"))
            assertEquals(true, preferences.values["session_invalidated"])
            assertEquals(deviceId, preferences.diskSnapshot()["device_id"])
            assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))

            val restarted = DeviceIdStore(preferences.restart())
            assertEquals(deviceId, restarted.load())

            release.countDown()
            assertTrue(result.get(5, TimeUnit.SECONDS))
            assertNull(store.load())
            assertNull(DeviceIdStore(preferences.restart()).load())
        } finally {
            release.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `save com falha total mantem incerteza em memoria e o estado antigo no disco`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        preferences.failAllCommits()

        assertFalse(store.save(otherDeviceId))
        assertNull(store.load())
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))
        val restarted = DeviceIdStore(preferences.restart())
        assertEquals(deviceId, restarted.load())
    }

    @Test
    fun `reabertura apos beginInvalidation e antes do io nao reativa device id antigo e persistInvalidation atrasado retorna SUPERSEDED`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        // Activity A registra a invalidação em memória antes de o IO adquirir ioLock.
        val token = store.beginInvalidation(expectedDeviceId = deviceId)
        assertNotNull(token)

        // Activity B reabre compartilhando o mesmo DeviceIdStore: não reativa deviceId antigo.
        assertNull(store.load())

        // Activity B conclui novo pareamento antes de o IO da invalidação antiga rodar.
        assertTrue(store.save(otherDeviceId))
        assertEquals(otherDeviceId, store.load())

        // IO atrasado da Activity A finalmente roda: é superado e não toca no disco nem na memória.
        assertEquals(
            InvalidationPersistenceResult.SUPERSEDED,
            store.persistInvalidation(token!!),
        )
        assertEquals(otherDeviceId, store.load())
        assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))
        assertEquals(otherDeviceId, DeviceIdStore(preferences.restart()).load())
    }

    @Test
    fun `load nao bloqueia enquanto persistInvalidation aguarda commit lento em disco`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        val token = store.beginInvalidation(expectedDeviceId = deviceId)
        assertNotNull(token)

        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        preferences.beforeCommit = {
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        val executor = Executors.newSingleThreadExecutor()
        try {
            val result = executor.submit<InvalidationPersistenceResult> {
                store.persistInvalidation(token!!)
            }
            assertTrue(entered.await(5, TimeUnit.SECONDS))

            // Mesmo com ioLock preso no commit em disco, load() retorna imediatamente null.
            assertNull(store.load())

            release.countDown()
            assertEquals(InvalidationPersistenceResult.PERSISTED, result.get(5, TimeUnit.SECONDS))
            assertNull(DeviceIdStore(preferences.restart()).load())
        } finally {
            release.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `clear em andamento serializa save concorrente e preserva novo pareamento`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        val clearEntered = CountDownLatch(1)
        val releaseClear = CountDownLatch(1)
        val saveStarted = CountDownLatch(1)
        var firstCommit = true
        preferences.beforeCommit = {
            if (firstCommit) {
                firstCommit = false
                clearEntered.countDown()
                releaseClear.await(5, TimeUnit.SECONDS)
            }
        }
        val clearExecutor = Executors.newSingleThreadExecutor()
        val saveExecutor = Executors.newSingleThreadExecutor()
        try {
            val clearFuture = clearExecutor.submit<Boolean> { store.clear() }
            assertTrue(clearEntered.await(5, TimeUnit.SECONDS))

            val saveFuture = saveExecutor.submit<Boolean> {
                saveStarted.countDown()
                store.save(otherDeviceId)
            }
            assertTrue(saveStarted.await(5, TimeUnit.SECONDS))

            releaseClear.countDown()
            assertTrue(clearFuture.get(5, TimeUnit.SECONDS))
            assertTrue(saveFuture.get(5, TimeUnit.SECONDS))
            assertEquals(otherDeviceId, store.load())
            assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
            assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))
            assertEquals(otherDeviceId, DeviceIdStore(preferences.restart()).load())
        } finally {
            releaseClear.countDown()
            clearExecutor.shutdownNow()
            saveExecutor.shutdownNow()
        }
    }

    @Test
    fun `401 atrasado de sessao antiga nao inicia invalidacao quando novo device id esta salvo ou em andamento`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(otherDeviceId))

        // Novo device_id já está salvo: 401 atrasado da sessão antiga é ignorado.
        assertNull(store.beginInvalidation(expectedDeviceId = deviceId))
        assertEquals(otherDeviceId, store.load())

        // Também durante um save() em andamento de outro device_id.
        val thirdDeviceId = "44444444-4444-4444-8444-444444444444"
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        preferences.beforeCommit = {
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        val executor = Executors.newSingleThreadExecutor()
        try {
            val saveFuture = executor.submit<Boolean> { store.save(thirdDeviceId) }
            assertTrue(entered.await(5, TimeUnit.SECONDS))

            // Durante o save em andamento, load() é fail-closed e 401 antigo não interfere.
            assertNull(store.load())
            assertNull(store.beginInvalidation(expectedDeviceId = deviceId))

            release.countDown()
            assertTrue(saveFuture.get(5, TimeUnit.SECONDS))
            assertEquals(thirdDeviceId, store.load())
            assertEquals(thirdDeviceId, preferences.diskSnapshot()["device_id"])
        } finally {
            release.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `load concorrente com save ainda nao confirmado em disco retorna null`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        val saveEntered = CountDownLatch(1)
        val releaseSave = CountDownLatch(1)
        val executor = Executors.newSingleThreadExecutor()
        var saveFuture: java.util.concurrent.Future<Boolean>? = null
        preferences.beforeCommit = {
            saveEntered.countDown()
            releaseSave.await(5, TimeUnit.SECONDS)
        }
        preferences.beforeGetString = {
            preferences.beforeGetString = null
            // Após load() passar pela checagem inicial de stateLock, um save() concorrente
            // inicia e coloca otherDeviceId na memória antes da confirmação em disco.
            saveFuture = executor.submit<Boolean> { store.save(otherDeviceId) }
            assertTrue(saveEntered.await(5, TimeUnit.SECONDS))
            assertEquals(otherDeviceId, preferences.values["device_id"])
            assertEquals(deviceId, preferences.diskSnapshot()["device_id"])
        }
        try {
            // load() lê otherDeviceId não confirmado, mas a revalidação sob stateLock
            // detecta mudança de versão/invalidatedInMemory e devolve null.
            assertNull(store.load())

            releaseSave.countDown()
            assertTrue(saveFuture!!.get(5, TimeUnit.SECONDS))
            assertEquals(otherDeviceId, store.load())
            assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
        } finally {
            preferences.beforeGetString = null
            releaseSave.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `401 atrasado entre confirmacao do commit e finalizacao de save nao compromete novo pareamento`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))

        var staleInvalidationChecked = false
        preferences.afterCommit = {
            preferences.afterCommit = null
            assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
            assertNull(store.beginInvalidation(expectedDeviceId = deviceId))
            staleInvalidationChecked = true
        }

        assertTrue(store.save(otherDeviceId))
        assertTrue(staleInvalidationChecked)
        assertEquals(otherDeviceId, store.load())
        assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))
    }

    @Test
    fun `persistInvalidation FAILED conta commits reais rejeita token superado sem escrita e recupera com save`() {
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        assertEquals(1, preferences.commitCalls)

        val t1 = store.beginInvalidation(expectedDeviceId = deviceId)
        val t2 = store.beginInvalidation(expectedDeviceId = deviceId)
        assertNotNull(t1)
        assertNotNull(t2)
        assertTrue(t2!! > t1!!)
        // beginInvalidation() atua apenas em memória: nenhuma tentativa de commit.
        assertEquals(1, preferences.commitCalls)
        assertNull(store.load())

        preferences.failAllCommits()
        // persist(t2) falha: +2 commits (remoção principal + fallback da marca).
        assertEquals(InvalidationPersistenceResult.FAILED, store.persistInvalidation(t2))
        assertEquals(3, preferences.commitCalls)
        assertNull(store.load())
        assertEquals(deviceId, preferences.diskSnapshot()["device_id"])
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))

        // persist(t1) é superado: +0 commits (nenhuma nova tentativa de escrita).
        assertEquals(InvalidationPersistenceResult.SUPERSEDED, store.persistInvalidation(t1!!))
        assertEquals(3, preferences.commitCalls)
        assertNull(store.load())

        // Controle negativo: com o disco ainda falhando, save() retorna false e load() segue null (+2 commits: save + fallback).
        assertFalse(store.save(otherDeviceId))
        assertEquals(5, preferences.commitCalls)
        assertNull(store.load())

        // Recuperação: quando o disco volta a aceitar escrita, save() limpa uncertain e restaura load() (+1 commit).
        preferences.failAll = false
        assertTrue(store.save(otherDeviceId))
        assertEquals(6, preferences.commitCalls)
        assertEquals(otherDeviceId, store.load())
        assertEquals(otherDeviceId, preferences.diskSnapshot()["device_id"])
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))
        assertEquals(otherDeviceId, DeviceIdStore(preferences.restart()).load())
    }

    @Test
    fun `limitacao conhecida reinicio apos persistInvalidation FAILED preserva bloqueio em memoria e permite recuperacao posterior`() {
        // Limitação conhecida (não contrato): com falha total de gravação em disco (FAILED),
        // o garantido é fail-closed no mesmo processo (load() == null) e ausência da marca
        // session_invalidated em disco. Após reinício de processo, load() não lança exceção
        // nem corrompe o valor (pode retornar deviceId antigo ou null) e um save() posterior
        // com o disco recuperado funciona normalmente.
        val preferences = FakeSharedPreferences()
        val store = DeviceIdStore(preferences)
        assertTrue(store.save(deviceId))
        assertEquals(1, preferences.commitCalls)

        val token = store.beginInvalidation(expectedDeviceId = deviceId)
        assertNotNull(token)
        preferences.failAllCommits()

        assertEquals(InvalidationPersistenceResult.FAILED, store.persistInvalidation(token!!))
        assertEquals(3, preferences.commitCalls)
        assertNull(store.load())
        assertFalse(preferences.diskSnapshot().containsKey("session_invalidated"))

        val restarted = DeviceIdStore(preferences.restart())
        val loadedAfterRestart = restarted.load()
        assertTrue(loadedAfterRestart == null || loadedAfterRestart == deviceId)
        assertTrue(restarted.save(otherDeviceId))
        assertEquals(otherDeviceId, restarted.load())
    }

    private fun requestIdOf(body: ByteArray): String {
        val text = String(body, Charsets.UTF_8)
        val prefix = "{\"request_id\":\""
        assertTrue(text.startsWith(prefix))
        return text.substring(prefix.length, prefix.length + 36)
    }

    private data class Response(val status: Int, val body: String)

    private class MiniHttpServer(
        private val handler: (RecordedRequest) -> Response,
    ) {
        private val serverSocket = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        private val thread = Thread { runLoop() }.apply { isDaemon = true }
        @Volatile
        private var running = true

        val port: Int get() = serverSocket.localPort

        fun start() {
            thread.start()
        }

        fun stop() {
            running = false
            try {
                serverSocket.close()
            } catch (_: Exception) {
                Unit
            }
            try {
                thread.join(2_000)
            } catch (_: InterruptedException) {
                Unit
            }
        }

        private fun runLoop() {
            while (running) {
                val socket = try {
                    serverSocket.accept()
                } catch (_: Exception) {
                    break
                }
                try {
                    socket.use { handle(it) }
                } catch (_: Exception) {
                    Unit
                }
            }
        }

        private fun handle(socket: Socket) {
            socket.soTimeout = 5_000
            val input = socket.getInputStream()
            val requestLine = readLine(input) ?: return
            val parts = requestLine.split(" ", limit = 3)
            if (parts.size < 2) return
            val method = parts[0]
            val path = parts[1].substringBefore('?')
            val headers = mutableMapOf<String, String>()
            while (true) {
                val line = readLine(input) ?: break
                if (line.isEmpty()) break
                val separator = line.indexOf(':')
                if (separator > 0) {
                    headers[line.substring(0, separator).trim()] = line.substring(separator + 1).trim()
                }
            }
            val contentLength = headers.entries
                .firstOrNull { it.key.equals("Content-Length", ignoreCase = true) }
                ?.value
                ?.toIntOrNull()
                ?: 0
            val bodyBuffer = ByteArray(contentLength)
            var read = 0
            while (read < contentLength) {
                val count = input.read(bodyBuffer, read, contentLength - read)
                if (count < 0) break
                read += count
            }
            val body = if (read == contentLength) bodyBuffer else bodyBuffer.copyOf(read)
            val response = handler(RecordedRequest(method, path, headers, body))
            val bytes = response.body.toByteArray(Charsets.UTF_8)
            val reason = when (response.status) {
                200 -> "OK"
                201 -> "Created"
                401 -> "Unauthorized"
                404 -> "Not Found"
                413 -> "Payload Too Large"
                500 -> "Internal Server Error"
                502 -> "Bad Gateway"
                503 -> "Service Unavailable"
                else -> "Status"
            }
            val head = "HTTP/1.1 ${response.status} $reason\r\n" +
                "Content-Type: application/json\r\n" +
                "Cache-Control: no-store\r\n" +
                "Content-Length: ${bytes.size}\r\n" +
                "Connection: close\r\n\r\n"
            val output = socket.getOutputStream()
            output.write(head.toByteArray(Charsets.US_ASCII))
            output.write(bytes)
            output.flush()
        }

        private fun readLine(input: InputStream): String? {
            val bytes = ByteArrayOutputStream()
            while (true) {
                val value = input.read()
                if (value < 0) {
                    return if (bytes.size() == 0) {
                        null
                    } else {
                        String(bytes.toByteArray(), Charsets.ISO_8859_1)
                    }
                }
                if (value == '\n'.code) {
                    val line = bytes.toByteArray()
                    val length = if (line.isNotEmpty() && line.last() == '\r'.code.toByte()) {
                        line.size - 1
                    } else {
                        line.size
                    }
                    return String(line, 0, length, Charsets.ISO_8859_1)
                }
                bytes.write(value)
            }
        }
    }

    private data class RecordedRequest(
        val method: String,
        val path: String,
        val headers: Map<String, String>,
        val body: ByteArray,
    ) {
        fun header(name: String): String? =
            headers.entries.firstOrNull { it.key.equals(name, ignoreCase = true) }?.value
    }

    private class FakeSigner : ElionSigner {
        private val keyPair = KeyPairGenerator.getInstance("EC").apply {
            initialize(ECGenParameterSpec("secp256r1"))
        }.generateKeyPair()

        override fun publicKeyUncompressedHex(): String {
            val publicKey = keyPair.public as ECPublicKey
            val x = fixed32(publicKey.w.affineX)
            val y = fixed32(publicKey.w.affineY)
            val bytes = ByteArray(65)
            bytes[0] = 0x04
            System.arraycopy(x, 0, bytes, 1, 32)
            System.arraycopy(y, 0, bytes, 33, 32)
            return ElionProtocol.hexLower(bytes)
        }

        override fun signDer(message: ByteArray): ByteArray {
            val signer = Signature.getInstance("SHA256withECDSA")
            signer.initSign(keyPair.private)
            signer.update(message)
            return signer.sign()
        }

        fun verify(message: ByteArray, signatureHex: String): Boolean {
            val signatureBytes = hexToBytes(signatureHex) ?: return false
            val verifier = Signature.getInstance("SHA256withECDSA")
            verifier.initVerify(keyPair.public)
            verifier.update(message)
            return verifier.verify(signatureBytes)
        }

        private fun fixed32(value: BigInteger): ByteArray {
            val bytes = value.toByteArray()
            if (bytes.size == 32) return bytes
            if (bytes.size > 32) return bytes.copyOfRange(bytes.size - 32, bytes.size)
            val out = ByteArray(32)
            System.arraycopy(bytes, 0, out, 32 - bytes.size, bytes.size)
            return out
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
    }

    private class FakeSharedPreferences private constructor(
        val values: MutableMap<String, Any?>,
        val disk: MutableMap<String, Any?>,
    ) : SharedPreferences {
        constructor() : this(mutableMapOf(), mutableMapOf())
        constructor(disk: Map<String, Any?>) : this(HashMap(disk), HashMap(disk))

        val commitResults = ArrayDeque<Boolean>()
        var failAll = false
        @Volatile
        var commitCalls = 0
        @Volatile
        var beforeCommit: (() -> Unit)? = null
        @Volatile
        var afterCommit: (() -> Unit)? = null
        @Volatile
        var beforeGetString: (() -> Unit)? = null

        fun failNextCommit() {
            commitResults.addLast(false)
        }

        fun failAllCommits() {
            failAll = true
        }

        fun diskSnapshot(): Map<String, Any?> = HashMap(disk)

        fun restart(): FakeSharedPreferences = FakeSharedPreferences(diskSnapshot())

        override fun getAll(): MutableMap<String, *> = HashMap(values)

        override fun getString(key: String, defValue: String?): String? {
            beforeGetString?.invoke()
            return values[key] as? String ?: defValue
        }

        @Suppress("UNCHECKED_CAST")
        override fun getStringSet(key: String, defValues: MutableSet<String>?): MutableSet<String>? =
            values[key] as? MutableSet<String> ?: defValues

        override fun getInt(key: String, defValue: Int): Int = values[key] as? Int ?: defValue

        override fun getLong(key: String, defValue: Long): Long = values[key] as? Long ?: defValue

        override fun getFloat(key: String, defValue: Float): Float = values[key] as? Float ?: defValue

        override fun getBoolean(key: String, defValue: Boolean): Boolean =
            values[key] as? Boolean ?: defValue

        override fun contains(key: String): Boolean = values.containsKey(key)

        override fun edit(): SharedPreferences.Editor = FakeEditor(this)

        override fun registerOnSharedPreferenceChangeListener(
            listener: SharedPreferences.OnSharedPreferenceChangeListener?,
        ) = Unit

        override fun unregisterOnSharedPreferenceChangeListener(
            listener: SharedPreferences.OnSharedPreferenceChangeListener?,
        ) = Unit
    }

    private class FakeEditor(private val preferences: FakeSharedPreferences) : SharedPreferences.Editor {
        override fun putString(key: String, value: String?): SharedPreferences.Editor {
            preferences.values[key] = value
            return this
        }

        override fun putStringSet(
            key: String,
            values: MutableSet<String>?,
        ): SharedPreferences.Editor {
            preferences.values[key] = values
            return this
        }

        override fun putInt(key: String, value: Int): SharedPreferences.Editor {
            preferences.values[key] = value
            return this
        }

        override fun putLong(key: String, value: Long): SharedPreferences.Editor {
            preferences.values[key] = value
            return this
        }

        override fun putFloat(key: String, value: Float): SharedPreferences.Editor {
            preferences.values[key] = value
            return this
        }

        override fun putBoolean(key: String, value: Boolean): SharedPreferences.Editor {
            preferences.values[key] = value
            return this
        }

        override fun remove(key: String): SharedPreferences.Editor {
            preferences.values.remove(key)
            return this
        }

        override fun clear(): SharedPreferences.Editor {
            preferences.values.clear()
            return this
        }

        override fun commit(): Boolean {
            preferences.commitCalls++
            preferences.beforeCommit?.invoke()
            val success = if (preferences.failAll) {
                false
            } else {
                preferences.commitResults.removeFirstOrNull() ?: true
            }
            if (success) {
                preferences.disk.clear()
                preferences.disk.putAll(preferences.values)
            }
            preferences.afterCommit?.invoke()
            return success
        }

        override fun apply() = Unit
    }
}
