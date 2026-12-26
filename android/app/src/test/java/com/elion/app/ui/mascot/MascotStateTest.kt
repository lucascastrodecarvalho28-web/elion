package com.elion.app.ui.mascot

import com.elion.app.R
import com.elion.app.data.DeviceIdStorage
import com.elion.app.data.InvalidationPersistenceResult
import com.elion.app.network.ElionChatApi
import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.genericMessage
import com.elion.app.ui.chat.ChatMessage
import com.elion.app.ui.chat.ChatUiState
import com.elion.app.ui.chat.ChatViewModel
import com.elion.app.ui.chat.isListNearBottom
import com.elion.app.ui.chat.mascotStatusStringRes
import com.elion.app.ui.chat.shouldAutoScrollOnNewMessages
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.atomic.AtomicInteger
import kotlin.coroutines.CoroutineContext

@OptIn(ExperimentalCoroutinesApi::class)
class MascotStateTest {
    private val deviceId = "11111111-1111-4111-8111-111111111111"
    private val marker = "B6_MARKER_SECRETO"

    private lateinit var testDispatcher: TestDispatcher
    private lateinit var api: FakeChatApi
    private lateinit var storage: FakeDeviceIdStorage
    private lateinit var nextRequestId: AtomicInteger

    @Before
    fun setUp() {
        testDispatcher = StandardTestDispatcher()
        Dispatchers.setMain(testDispatcher)
        api = FakeChatApi()
        storage = FakeDeviceIdStorage(deviceId)
        nextRequestId = AtomicInteger(0)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `estado inicial vazio e digitacao resultam em IDLE`() {
        assertEquals(MascotState.IDLE, deriveMascotState(ChatUiState()))
        assertEquals(MascotState.IDLE, deriveMascotState(ChatUiState(input = "Olá")))
        assertEquals(MascotState.IDLE, deriveMascotState(ChatUiState(input = "   ")))
    }

    @Test
    fun `unauthenticated e invalidationPending prevalecem sobre todos os outros estados`() {
        val replyMessages = listOf(
            ChatMessage(id = 1L, fromUser = true, text = "Oi"),
            ChatMessage(id = 2L, fromUser = false, text = "Resposta"),
        )
        val cases = listOf(
            ChatUiState(
                messages = replyMessages,
                isLoading = true,
                errorMessage = "Erro",
                unauthenticated = true,
                invalidationPending = false,
            ),
            ChatUiState(
                messages = replyMessages,
                isLoading = true,
                errorMessage = "Erro",
                unauthenticated = false,
                invalidationPending = true,
            ),
            ChatUiState(
                messages = replyMessages,
                isLoading = true,
                errorMessage = "Erro",
                unauthenticated = true,
                invalidationPending = true,
            ),
            ChatUiState(
                messages = replyMessages,
                errorMessage = "Erro",
                unauthenticated = true,
            ),
            ChatUiState(
                messages = replyMessages,
                invalidationPending = true,
            ),
        )

        for (state in cases) {
            assertEquals(MascotState.IDLE, deriveMascotState(state))
            assertFalse(shouldAnimateContinuously(state, animationsEnabled = true))
            assertFalse(shouldAnimateContinuously(state, animationsEnabled = false))
        }
    }

    @Test
    fun `SENDING prevalece sobre ERROR e REPLIED`() {
        val replyMessages = listOf(
            ChatMessage(id = 1L, fromUser = true, text = "Oi"),
            ChatMessage(id = 2L, fromUser = false, text = "Resposta"),
        )
        val state = ChatUiState(
            messages = replyMessages,
            isLoading = true,
            errorMessage = genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE),
            canResend = true,
        )

        assertEquals(MascotState.SENDING, deriveMascotState(state))
        assertTrue(shouldAnimateContinuously(state, animationsEnabled = true))
        assertFalse(shouldAnimateContinuously(state, animationsEnabled = false))
    }

    @Test
    fun `ERROR prevalece sobre REPLIED para erro local e de rede`() {
        val replyMessages = listOf(
            ChatMessage(id = 1L, fromUser = true, text = "Oi"),
            ChatMessage(id = 2L, fromUser = false, text = "Resposta"),
        )
        val localError = ChatUiState(
            messages = replyMessages,
            errorMessage = ChatViewModel.EMPTY_MESSAGE,
            canResend = false,
        )
        val networkError = ChatUiState(
            messages = replyMessages,
            errorMessage = genericMessage(ElionErrorKind.PROVIDER_UNAVAILABLE),
            canResend = true,
        )

        assertEquals(MascotState.ERROR, deriveMascotState(localError))
        assertFalse(shouldAnimateContinuously(localError, animationsEnabled = true))
        assertEquals(MascotState.ERROR, deriveMascotState(networkError))
        assertFalse(shouldAnimateContinuously(networkError, animationsEnabled = true))
    }

    @Test
    fun `REPLIED fica ativo com resposta e input vazio e volta para IDLE ao digitar`() {
        val replyMessages = listOf(
            ChatMessage(id = 1L, fromUser = true, text = "Oi"),
            ChatMessage(id = 2L, fromUser = false, text = "Resposta"),
        )
        val replied = ChatUiState(messages = replyMessages, input = "")
        val typingAfterReply = ChatUiState(messages = replyMessages, input = "N")
        val whitespaceAfterReply = ChatUiState(messages = replyMessages, input = " ")
        val userLastMessage = ChatUiState(
            messages = listOf(ChatMessage(id = 1L, fromUser = true, text = "Oi")),
            input = "",
        )

        assertEquals(MascotState.REPLIED, deriveMascotState(replied))
        assertEquals(MascotState.IDLE, deriveMascotState(typingAfterReply))
        assertEquals(MascotState.IDLE, deriveMascotState(whitespaceAfterReply))
        assertEquals(MascotState.IDLE, deriveMascotState(userLastMessage))
    }

    @Test
    fun `snapshot de cancelamento resulta em IDLE sem animacao continua`() {
        val cancelled = ChatUiState(
            messages = listOf(ChatMessage(id = 1L, fromUser = true, text = "Cancelada")),
            isLoading = false,
            errorMessage = null,
            canResend = true,
        )

        assertEquals(MascotState.IDLE, deriveMascotState(cancelled))
        assertFalse(shouldAnimateContinuously(cancelled, animationsEnabled = true))
    }

    @Test
    fun `politica de animacao continua permite somente SENDING com animacoes habilitadas`() {
        for (state in MascotState.entries) {
            assertEquals(
                "state=$state, animationsEnabled=true",
                state == MascotState.SENDING,
                shouldAnimateContinuously(state, animationsEnabled = true),
            )
            assertFalse(
                "state=$state, animationsEnabled=false",
                shouldAnimateContinuously(state, animationsEnabled = false),
            )
        }

        assertTrue(shouldAnimateContinuously(ChatUiState(isLoading = true), animationsEnabled = true))
        assertFalse(shouldAnimateContinuously(ChatUiState(isLoading = true), animationsEnabled = false))
        assertFalse(
            shouldAnimateContinuously(
                ChatUiState(isLoading = true, unauthenticated = true),
                animationsEnabled = true,
            ),
        )
        assertFalse(
            shouldAnimateContinuously(
                ChatUiState(isLoading = true, invalidationPending = true),
                animationsEnabled = true,
            ),
        )
    }

    @Test
    fun `integracao com ChatViewModel cobre envio resposta erro reenvio e 401`() = runTest(testDispatcher) {
        val queuedIo = ArrayDeque<Runnable>()
        val manualIoDispatcher = object : CoroutineDispatcher() {
            override fun dispatch(context: CoroutineContext, block: Runnable) {
                queuedIo.addLast(block)
            }
        }
        api.results.add(ElionOutcome.Success(ChatReply("Resposta 1")))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.PROVIDER_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Resposta 2")))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))

        val viewModel = newViewModel(manualIoDispatcher)
        viewModel.onSessionPaired(deviceId, 1)
        assertEquals(MascotState.IDLE, deriveMascotState(viewModel.uiState.value))

        // Erro local de mensagem vazia.
        viewModel.send()
        assertEquals(ChatViewModel.EMPTY_MESSAGE, viewModel.uiState.value.errorMessage)
        assertEquals(MascotState.ERROR, deriveMascotState(viewModel.uiState.value))
        assertFalse(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))

        // Digitação e primeiro envio com sucesso.
        viewModel.onInputChanged("Olá")
        assertEquals(MascotState.IDLE, deriveMascotState(viewModel.uiState.value))
        viewModel.send()
        runCurrent()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))
        assertTrue(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))
        assertFalse(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = false))

        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()
        assertEquals(MascotState.REPLIED, deriveMascotState(viewModel.uiState.value))
        assertFalse(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))

        // Nova digitação volta para IDLE; falha de provedor entra em ERROR.
        viewModel.onInputChanged("Segunda")
        assertEquals(MascotState.IDLE, deriveMascotState(viewModel.uiState.value))
        viewModel.send()
        runCurrent()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))

        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()
        assertEquals(MascotState.ERROR, deriveMascotState(viewModel.uiState.value))
        assertTrue(viewModel.uiState.value.canResend)
        assertEquals(
            genericMessage(ElionErrorKind.PROVIDER_UNAVAILABLE),
            viewModel.uiState.value.errorMessage,
        )
        assertFalse(viewModel.uiState.value.errorMessage!!.contains(marker))

        // Reenvio explícito preserva o mesmo request_id e conclui em REPLIED.
        viewModel.resend()
        runCurrent()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))

        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()
        assertEquals(MascotState.REPLIED, deriveMascotState(viewModel.uiState.value))
        assertEquals(3, api.calls.size)
        assertEquals(api.calls[1].requestId, api.calls[2].requestId)

        // 401: invalidação pendente e pós-IO permanecem em IDLE sem animação de envio.
        viewModel.onInputChanged("Terceira")
        viewModel.send()
        runCurrent()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))

        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertTrue(viewModel.uiState.value.invalidationPending)
        assertEquals(0, storage.clearCalls)
        assertNull(storage.load())
        assertEquals(MascotState.IDLE, deriveMascotState(viewModel.uiState.value))
        assertFalse(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))

        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals(1, storage.clearCalls)
        assertNull(storage.stored)
        assertEquals(MascotState.IDLE, deriveMascotState(viewModel.uiState.value))
        assertFalse(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))
    }

    @Test
    fun `integracao com ChatViewModel em cancelamento retorna para IDLE e permite reenvio`() = runTest(testDispatcher) {
        api.results.add(CancellationException("cancelado"))
        api.results.add(ElionOutcome.Success(ChatReply("Resposta após cancelamento")))
        val viewModel = newViewModel(testDispatcher)
        viewModel.onSessionPaired(deviceId, 1)

        viewModel.onInputChanged("Cancelada")
        viewModel.send()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))
        assertTrue(shouldAnimateContinuously(viewModel.uiState.value, animationsEnabled = true))

        advanceUntilIdle()
        val afterCancel = viewModel.uiState.value
        assertFalse(afterCancel.isLoading)
        assertNull(afterCancel.errorMessage)
        assertTrue(afterCancel.canResend)
        assertEquals(MascotState.IDLE, deriveMascotState(afterCancel))
        assertFalse(shouldAnimateContinuously(afterCancel, animationsEnabled = true))

        viewModel.resend()
        assertEquals(MascotState.SENDING, deriveMascotState(viewModel.uiState.value))

        advanceUntilIdle()
        assertEquals(MascotState.REPLIED, deriveMascotState(viewModel.uiState.value))
        assertEquals(2, api.calls.size)
        assertEquals(api.calls[0].requestId, api.calls[1].requestId)
    }

    @Test
    fun `shouldAutoScrollOnNewMessages respeita lote consecutivo leitura antiga restauracao e limpeza`() {
        val baseMessages = listOf(
            ChatMessage(id = 1L, text = "oi", fromUser = true),
            ChatMessage(id = 2L, text = "ola", fromUser = false),
        )
        val withAssistantReply = baseMessages + ChatMessage(id = 3L, text = "resposta", fromUser = false)
        val withUserMessage = baseMessages + ChatMessage(id = 3L, text = "nova", fromUser = true)
        val withUserAndFastReply = baseMessages + listOf(
            ChatMessage(id = 3L, text = "nova", fromUser = true),
            ChatMessage(id = 4L, text = "resposta rapida", fromUser = false),
        )
        val withTwoAssistantReplies = baseMessages + listOf(
            ChatMessage(id = 3L, text = "parte 1", fromUser = false),
            ChatMessage(id = 4L, text = "parte 2", fromUser = false),
        )

        // Resposta do assistente perto do fim: rola.
        assertTrue(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 2,
                messages = withAssistantReply,
                wasNearBottom = true,
            ),
        )
        // Resposta do assistente enquanto lê mensagens antigas: não rola.
        assertFalse(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 2,
                messages = withAssistantReply,
                wasNearBottom = false,
            ),
        )
        // Envio do usuário enquanto lê mensagens antigas: rola.
        assertTrue(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 2,
                messages = withUserMessage,
                wasNearBottom = false,
            ),
        )
        // Mensagem do usuário e resposta rápida no mesmo lote (B6.2-01/B6.2-02): rola.
        assertTrue(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 2,
                messages = withUserAndFastReply,
                wasNearBottom = false,
            ),
        )
        // Somente respostas consecutivas do assistente enquanto lê antigas: não rola.
        assertFalse(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 2,
                messages = withTwoAssistantReplies,
                wasNearBottom = false,
            ),
        )
        // Contagem igual (restauração de posição, digitação ou loading): não rola.
        assertFalse(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 3,
                messages = withUserMessage,
                wasNearBottom = true,
            ),
        )
        // Limpeza da sessão ou redução da lista: não rola.
        assertFalse(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 3,
                messages = emptyList(),
                wasNearBottom = true,
            ),
        )
        assertFalse(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = 4,
                messages = baseMessages,
                wasNearBottom = true,
            ),
        )
        // Limite negativo de previousMessageCount: seguro (coerceIn) e identifica mensagem do usuário.
        assertTrue(
            shouldAutoScrollOnNewMessages(
                previousMessageCount = -1,
                messages = withAssistantReply,
                wasNearBottom = false,
            ),
        )
    }

    @Test
    fun `isListNearBottom trata lista vazia e mensagem longa corretamente`() {
        assertTrue(
            isListNearBottom(
                totalItemsCount = 0,
                lastVisibleIndex = -1,
                lastVisibleEndOffset = 0,
                viewportEndOffset = 800,
                canScrollForward = false,
                bottomThresholdPx = 100,
            ),
        )
        assertTrue(
            isListNearBottom(
                totalItemsCount = 5,
                lastVisibleIndex = 4,
                lastVisibleEndOffset = 790,
                viewportEndOffset = 800,
                canScrollForward = false,
                bottomThresholdPx = 100,
            ),
        )
        // Usuário lendo mensagens antigas (não vê o último item).
        assertFalse(
            isListNearBottom(
                totalItemsCount = 10,
                lastVisibleIndex = 6,
                lastVisibleEndOffset = 800,
                viewportEndOffset = 800,
                canScrollForward = true,
                bottomThresholdPx = 100,
            ),
        )
        // Última mensagem longa com usuário no topo dela: não está perto do fim.
        assertFalse(
            isListNearBottom(
                totalItemsCount = 5,
                lastVisibleIndex = 4,
                lastVisibleEndOffset = 1400,
                viewportEndOffset = 800,
                canScrollForward = true,
                bottomThresholdPx = 100,
            ),
        )
        // Última mensagem longa dentro da tolerância final: está perto do fim.
        assertTrue(
            isListNearBottom(
                totalItemsCount = 5,
                lastVisibleIndex = 4,
                lastVisibleEndOffset = 880,
                viewportEndOffset = 800,
                canScrollForward = true,
                bottomThresholdPx = 100,
            ),
        )
    }

    @Test
    fun `mascotStatusStringRes mapeia todos os quatro estados reais`() {
        assertEquals(R.string.chat_status_idle, mascotStatusStringRes(MascotState.IDLE))
        assertEquals(R.string.chat_status_sending, mascotStatusStringRes(MascotState.SENDING))
        assertEquals(R.string.chat_status_replied, mascotStatusStringRes(MascotState.REPLIED))
        assertEquals(R.string.chat_status_error, mascotStatusStringRes(MascotState.ERROR))
    }

    @Test
    fun `mascotGlyphKind diferencia todos os quatro estados por forma`() {
        val kinds = MascotState.entries.map(::mascotGlyphKind)
        assertEquals(4, kinds.toSet().size)
        assertEquals(MascotGlyphKind.CIRCULAR_EYES, mascotGlyphKind(MascotState.IDLE))
        assertEquals(MascotGlyphKind.HORIZONTAL_BARS, mascotGlyphKind(MascotState.SENDING))
        assertEquals(MascotGlyphKind.ARCHED_EYES, mascotGlyphKind(MascotState.REPLIED))
        assertEquals(MascotGlyphKind.EXCLAMATION, mascotGlyphKind(MascotState.ERROR))
    }

    @Test
    fun `mascotBarWidthFraction respeita modo estatico e limites de pulso`() {
        val staticBars = (0..2).map { mascotBarWidthFraction(it, phase = 0.5f, animateContinuously = false) }
        assertEquals(listOf(0.92f, 0.72f, 0.52f), staticBars)

        val phases = listOf(0f, 0.25f, 0.5f, 0.75f, 1f)
        for (phase in phases) {
            for (index in 0..2) {
                val fraction = mascotBarWidthFraction(index, phase = phase, animateContinuously = true)
                assertTrue("fraction=$fraction fora do intervalo [0.45, 1.0]", fraction in 0.45f..1f)
            }
        }
        // Pulso varia entre barras no mesmo instante.
        val animatedAtStart = (0..2).map { mascotBarWidthFraction(it, phase = 0f, animateContinuously = true) }
        assertTrue(animatedAtStart.toSet().size > 1)
    }

    private fun newViewModel(ioDispatcher: CoroutineDispatcher): ChatViewModel = ChatViewModel(
        api = api,
        deviceIdStorage = storage,
        ioDispatcher = ioDispatcher,
        requestIdFactory = {
            "22222222-2222-4222-8222-${nextRequestId.incrementAndGet().toString().padStart(12, '0')}"
        },
    )

    private data class RecordedCall(
        val deviceId: String,
        val requestId: String,
        val message: String,
    )

    private class FakeChatApi : ElionChatApi {
        val calls = mutableListOf<RecordedCall>()
        val results = ArrayDeque<Any>()

        override fun chat(deviceId: String, requestId: String, message: String): ElionOutcome<ChatReply> {
            calls.add(RecordedCall(deviceId, requestId, message))
            return when (val next = results.removeFirstOrNull()) {
                is CancellationException -> throw next
                is RuntimeException -> throw next
                is ElionOutcome<*> -> @Suppress("UNCHECKED_CAST") (next as ElionOutcome<ChatReply>)
                else -> ElionOutcome.Failure(ElionErrorKind.SERVER_ERROR, "padrão")
            }
        }
    }

    private class FakeDeviceIdStorage(initialStored: String?) : DeviceIdStorage {
        private val lock = Any()
        private var version = 0L
        private var invalidatedInMemory = false

        var stored: String? = initialStored
            set(value) {
                synchronized(lock) {
                    field = value
                    if (value != null) {
                        invalidatedInMemory = false
                        version++
                    }
                }
            }

        @Volatile
        var clearCalls = 0

        override fun load(): String? = synchronized(lock) {
            if (invalidatedInMemory) null else stored
        }

        override fun save(deviceId: String): Boolean {
            synchronized(lock) {
                version++
                stored = deviceId
                invalidatedInMemory = false
            }
            return true
        }

        override fun beginInvalidation(expectedDeviceId: String?): Long? = synchronized(lock) {
            if (expectedDeviceId != null && !invalidatedInMemory && stored != null && stored != expectedDeviceId) {
                return null
            }
            invalidatedInMemory = true
            ++version
        }

        override fun persistInvalidation(token: Long): InvalidationPersistenceResult = synchronized(lock) {
            if (token != version) return InvalidationPersistenceResult.SUPERSEDED
            clearCalls++
            stored = null
            InvalidationPersistenceResult.PERSISTED
        }

        override fun clear(): Boolean {
            val token = beginInvalidation(expectedDeviceId = null) ?: return false
            return persistInvalidation(token) == InvalidationPersistenceResult.PERSISTED
        }
    }
}
