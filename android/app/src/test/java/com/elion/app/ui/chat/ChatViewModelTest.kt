package com.elion.app.ui.chat

import androidx.lifecycle.viewModelScope
import com.elion.app.data.DeviceIdStorage
import com.elion.app.data.InvalidationPersistenceResult
import com.elion.app.network.ElionChatApi
import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.genericMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import kotlinx.coroutines.asCoroutineDispatcher
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

@OptIn(ExperimentalCoroutinesApi::class)
class ChatViewModelTest {
    private val deviceId = "11111111-1111-4111-8111-111111111111"
    private val otherDeviceId = "33333333-3333-4333-8333-333333333333"
    private val marker = "B5_MARKER_SECRETO"

    private lateinit var testDispatcher: TestDispatcher
    private lateinit var api: FakeChatApi
    private lateinit var storage: FakeDeviceIdStorage

    @Before
    fun setUp() {
        testDispatcher = StandardTestDispatcher()
        Dispatchers.setMain(testDispatcher)
        api = FakeChatApi()
        storage = FakeDeviceIdStorage(deviceId)
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `mensagem nova gera request id valido e envia uma vez`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Success(ChatReply("Resposta do assistente")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Olá Elion")
        viewModel.send()
        assertTrue(viewModel.uiState.value.isLoading)
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(1, api.calls.size)
        val call = api.calls[0]
        assertEquals(deviceId, call.deviceId)
        assertEquals("Olá Elion", call.message)
        assertTrue(call.requestId.matches(Regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")))
        assertEquals(listOf(true to "Olá Elion", false to "Resposta do assistente"), messagesOf(state))
        assertEquals("", state.input)
        assertFalse(state.isLoading)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.unauthenticated)
    }

    @Test
    fun `mensagem nova depois de sucesso usa outro request id`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Success(ChatReply("Um")))
        api.results.add(ElionOutcome.Success(ChatReply("Dois")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Primeira")
        viewModel.send()
        advanceUntilIdle()
        viewModel.onInputChanged("Segunda")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertNotEquals(api.calls[0].requestId, api.calls[1].requestId)
        assertEquals(4, viewModel.uiState.value.messages.size)
    }

    @Test
    fun `falha mostra mensagem estatica e reenvio preserva request id sem duplicar mensagem`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.SERVICE_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Depois do reenvio")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem pendente")
        viewModel.send()
        advanceUntilIdle()

        var state = viewModel.uiState.value
        assertEquals(genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE), state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertTrue(state.canResend)
        assertEquals(listOf(true to "Mensagem pendente"), messagesOf(state))

        viewModel.resend()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(2, api.calls.size)
        assertEquals(api.calls[0].requestId, api.calls[1].requestId)
        assertEquals(api.calls[0].message, api.calls[1].message)
        assertEquals(
            listOf(true to "Mensagem pendente", false to "Depois do reenvio"),
            messagesOf(state),
        )
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
    }

    @Test
    fun `botao enviar com texto pendente reutiliza o mesmo request id`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.PROVIDER_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.PROVIDER_UNAVAILABLE, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem igual")
        viewModel.send()
        advanceUntilIdle()
        viewModel.send()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(api.calls[0].requestId, api.calls[1].requestId)
        assertEquals("Mensagem igual", api.calls[1].message)
        assertEquals(listOf(true to "Mensagem igual"), messagesOf(viewModel.uiState.value))
        assertEquals(
            genericMessage(ElionErrorKind.PROVIDER_UNAVAILABLE),
            viewModel.uiState.value.errorMessage,
        )
    }

    @Test
    fun `editar o texto depois de falha gera novo request id`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.CONFLICT, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Ok")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Texto antigo")
        viewModel.send()
        advanceUntilIdle()
        viewModel.onInputChanged("Texto novo")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertNotEquals(api.calls[0].requestId, api.calls[1].requestId)
        assertEquals("Texto novo", api.calls[1].message)
        assertEquals(
            listOf(true to "Texto antigo", true to "Texto novo", false to "Ok"),
            messagesOf(viewModel.uiState.value),
        )
    }

    @Test
    fun `mensagem vazia nao chama a rede`() = runTest(testDispatcher) {
        val viewModel = newViewModel()
        viewModel.onInputChanged("   ")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(ChatViewModel.EMPTY_MESSAGE, viewModel.uiState.value.errorMessage)
        assertEquals(0, api.calls.size)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
    }

    @Test
    fun `submissao dupla sequencial enquanto carrega dispara uma chamada`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Success(ChatReply("Ok")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        viewModel.send()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertEquals(listOf(true to "Mensagem", false to "Ok"), messagesOf(viewModel.uiState.value))
    }

    @Test
    fun `submissoes concorrentes disparam somente uma chamada`() = runTest(testDispatcher) {
        val workers = 8
        repeat(20) {
            val localApi = FakeChatApi().apply {
                results.add(ElionOutcome.Success(ChatReply("Ok")))
            }
            val localStorage = FakeDeviceIdStorage(deviceId)
            val viewModel = ChatViewModel(localApi, localStorage, testDispatcher).apply {
                onSessionPaired(deviceId, 1)
            }
            viewModel.onInputChanged("Mensagem concorrente")

            val ready = CountDownLatch(workers)
            val start = CountDownLatch(1)
            val done = CountDownLatch(workers)

            val threads = List(workers) {
                Thread {
                    ready.countDown()
                    start.await()
                    viewModel.send()
                    done.countDown()
                }.apply { isDaemon = true }
            }
            threads.forEach { it.start() }
            assertTrue(ready.await(5, TimeUnit.SECONDS))
            start.countDown()
            assertTrue(done.await(5, TimeUnit.SECONDS))

            advanceUntilIdle()

            assertEquals(1, localApi.calls.size)
            assertEquals(
                listOf(true to "Mensagem concorrente", false to "Ok"),
                messagesOf(viewModel.uiState.value),
            )
        }
    }

    @Test
    fun `falha de rede nao reenvia sozinha`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.SERVICE_UNAVAILABLE, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Sem rede")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertTrue(viewModel.uiState.value.canResend)
        assertEquals(
            genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE),
            viewModel.uiState.value.errorMessage,
        )
    }

    @Test
    fun `cancelamento nao vira erro generico e mantem a mensagem pendente`() = runTest(testDispatcher) {
        api.results.add(CancellationException("cancelado"))
        api.results.add(ElionOutcome.Success(ChatReply("Resposta")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Cancelada")
        viewModel.send()
        advanceUntilIdle()

        var state = viewModel.uiState.value
        assertNull(state.errorMessage)
        assertFalse(state.isLoading)
        assertTrue(state.canResend)
        assertEquals(listOf(true to "Cancelada"), messagesOf(state))

        viewModel.resend()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(2, api.calls.size)
        assertEquals(api.calls[0].requestId, api.calls[1].requestId)
        assertEquals(listOf(true to "Cancelada", false to "Resposta"), messagesOf(state))
    }

    @Test
    fun `401 limpa device id e descarta o estado do chat`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Success(ChatReply("Antes")))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Primeira")
        viewModel.send()
        advanceUntilIdle()
        viewModel.onInputChanged("Segunda")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertNull(storage.stored)
        assertEquals(1, storage.clearCalls)
        assertTrue(state.messages.isEmpty())
        assertEquals("", state.input)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.isLoading)
    }

    @Test
    fun `nova sessao depois de 401 nao reaproveita mensagens nem request id pendente`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.SERVICE_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão nova")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem antiga")
        viewModel.send()
        advanceUntilIdle()
        val oldRequestId = api.calls[0].requestId
        viewModel.resend()
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value.unauthenticated)

        storage.stored = otherDeviceId
        viewModel.resetSession()
        assertEquals(ChatUiState(), viewModel.uiState.value)
        viewModel.onSessionPaired(otherDeviceId, 2)

        viewModel.onInputChanged("Mensagem nova")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(3, api.calls.size)
        assertNotEquals(oldRequestId, api.calls[2].requestId)
        assertEquals(otherDeviceId, api.calls[2].deviceId)
        assertEquals(
            listOf(true to "Mensagem nova", false to "Sessão nova"),
            messagesOf(state),
        )
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.unauthenticated)
    }

    @Test
    fun `falha ao limpar armazenamento nao mantem sessao autenticada nem vaza excecao`() = runTest(testDispatcher) {
        storage.throwOnClear = IllegalStateException(marker)
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertNull(state.errorMessage)
        assertTrue(state.messages.isEmpty())
        assertFalse(state.isLoading)
        assertEquals(deviceId, storage.stored)
    }

    @Test
    fun `clear falhou e envio antes de novo pareamento nao chama a api`() = runTest(testDispatcher) {
        storage.throwOnClear = IllegalStateException(marker)
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão nova")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertEquals(1, api.calls.size)

        // Limpeza visual feita pelo app: não pode liberar o envio.
        viewModel.resetSession()
        viewModel.onInputChanged("Tentativa antes de parear")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertFalse(viewModel.uiState.value.isLoading)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertEquals(deviceId, storage.stored)

        // Só um novo pareamento com sucesso libera a sessão.
        storage.throwOnClear = null
        storage.stored = otherDeviceId
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Depois do pareamento")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(otherDeviceId, api.calls[1].deviceId)
        assertEquals(
            listOf(true to "Depois do pareamento", false to "Sessão nova"),
            messagesOf(viewModel.uiState.value),
        )
    }

    @Test
    fun `sessao bloqueada ignora resetSession sem novo pareamento`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()
        assertNull(storage.stored)

        viewModel.resetSession()
        viewModel.onInputChanged("Outra mensagem")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)
    }

    @Test
    fun `excecao no load do armazenamento invalida a sessao sem vazar detalhe`() = runTest(testDispatcher) {
        storage.throwOnLoad = IllegalStateException(marker)
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(0, api.calls.size)
        assertTrue(state.unauthenticated)
        assertNull(state.errorMessage)
        assertTrue(state.messages.isEmpty())
        assertFalse(state.isLoading)
    }

    @Test
    fun `resultado de sessao antiga nao modifica a sessao nova`() = runTest(testDispatcher) {
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        api.beforeReturn = {
            started.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        api.results.add(ElionOutcome.Success(ChatReply("Resposta antiga")))
        api.results.add(ElionOutcome.Success(ChatReply("Resposta nova")))
        val ioExecutor = java.util.concurrent.Executors.newSingleThreadExecutor()
        val ioDispatcher = ioExecutor.asCoroutineDispatcher()
        try {
            val viewModel = ChatViewModel(
                api = api,
                deviceIdStorage = storage,
                ioDispatcher = ioDispatcher,
                requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
            )
            viewModel.onSessionPaired(deviceId, 1)
            viewModel.onInputChanged("Mensagem antiga")
            viewModel.send()
            runCurrent()
            assertTrue(started.await(5, TimeUnit.SECONDS))
            val oldRequestId = api.calls[0].requestId

            viewModel.resetSession()
            storage.stored = otherDeviceId
            viewModel.onSessionPaired(otherDeviceId, 2)
            release.countDown()
            // Espera a tarefa antiga terminar no executor de IO e processa a continuação dela.
            waitForIo(ioExecutor)
            runCurrent()

            assertEquals(1, api.returned)
            assertTrue(viewModel.uiState.value.messages.isEmpty())
            assertNull(viewModel.uiState.value.errorMessage)
            assertFalse(viewModel.uiState.value.isLoading)

            api.beforeReturn = null
            viewModel.onInputChanged("Mensagem nova")
            viewModel.send()
            runCurrent()
            // Espera a tarefa nova terminar no executor de IO e processa a continuação dela.
            waitForIo(ioExecutor)
            runCurrent()

            val state = viewModel.uiState.value
            assertEquals(2, api.calls.size)
            assertNotEquals(oldRequestId, api.calls[1].requestId)
            assertEquals(otherDeviceId, api.calls[1].deviceId)
            assertEquals(
                listOf(true to "Mensagem nova", false to "Resposta nova"),
                messagesOf(state),
            )
        } finally {
            release.countDown()
            ioExecutor.shutdownNow()
        }
    }

    @Test
    fun `reativacao repetida da mesma sessao preserva mensagens e request id pendente`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.SERVICE_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Depois do reenvio")))
        val viewModel = newViewModel()
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.onInputChanged("Mensagem pendente")
        viewModel.send()
        advanceUntilIdle()
        val pendingRequestId = api.calls[0].requestId
        assertTrue(viewModel.uiState.value.canResend)

        // Recomposição ou recriação da Activity repete a ativação da mesma sessão.
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.onSessionPaired(deviceId, 5)

        var state = viewModel.uiState.value
        assertEquals(listOf(true to "Mensagem pendente"), messagesOf(state))
        assertTrue(state.canResend)
        assertFalse(state.unauthenticated)

        viewModel.resend()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(2, api.calls.size)
        assertEquals(pendingRequestId, api.calls[1].requestId)
        assertEquals(
            listOf(true to "Mensagem pendente", false to "Depois do reenvio"),
            messagesOf(state),
        )
    }

    @Test
    fun `repeticao de evento antigo depois de 401 nao libera o envio`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertEquals(1, api.calls.size)

        viewModel.resetSession()
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.onSessionPaired(deviceId, 4)
        viewModel.onInputChanged("Tentativa")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)
    }

    @Test
    fun `novo pareamento valido permite iniciar outra sessao`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Success(ChatReply("Antiga")))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Nova")))
        val viewModel = newViewModel()
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.onInputChanged("Antes do 401")
        viewModel.send()
        advanceUntilIdle()
        val oldRequestId = api.calls[0].requestId

        viewModel.onInputChanged("Depois do 401")
        viewModel.send()
        advanceUntilIdle()
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertEquals(2, api.calls.size)

        // Evento antigo não libera; um pareamento novo (geração maior) libera.
        viewModel.onSessionPaired(deviceId, 5)
        viewModel.resetSession()
        // O pareamento novo salva o device_id antes de ativar a sessão.
        storage.stored = deviceId
        viewModel.onSessionPaired(deviceId, 6)
        viewModel.onInputChanged("Sessão nova")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(3, api.calls.size)
        assertNotEquals(oldRequestId, api.calls[2].requestId)
        assertEquals(deviceId, api.calls[2].deviceId)
        assertEquals(
            listOf(true to "Sessão nova", false to "Nova"),
            messagesOf(state),
        )
        assertFalse(state.unauthenticated)
        assertNull(state.errorMessage)
    }

    @Test
    fun `resetSession e onSessionPaired nao contornam invalidacao pendente`() = runTest(testDispatcher) {
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        storage.beforeClear = {
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão nova")))
        val executor = java.util.concurrent.Executors.newSingleThreadExecutor()
        val ioDispatcher = executor.asCoroutineDispatcher()
        try {
            val viewModel = ChatViewModel(
                api = api,
                deviceIdStorage = storage,
                ioDispatcher = ioDispatcher,
                requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
            )
            viewModel.onSessionPaired(deviceId, 1)
            viewModel.onInputChanged("Mensagem")
            viewModel.send()
            runCurrent()
            waitForIo(executor)
            runCurrent()
            runCurrent()
            assertTrue(entered.await(5, TimeUnit.SECONDS))

            var state = viewModel.uiState.value
            assertTrue(state.unauthenticated)
            assertTrue(state.invalidationPending)
            assertEquals(1, api.calls.size)

            // Enquanto a persistência não termina, nada libera a sessão.
            viewModel.resetSession()
            viewModel.onSessionPaired(otherDeviceId, 2)
            viewModel.onInputChanged("Tentativa")
            viewModel.send()
            viewModel.resend()
            state = viewModel.uiState.value
            assertTrue(state.unauthenticated)
            assertTrue(state.invalidationPending)
            assertTrue(state.messages.isEmpty())
            assertEquals(1, api.calls.size)

            release.countDown()
            waitForIo(executor)
            runCurrent()

            state = viewModel.uiState.value
            assertFalse(state.invalidationPending)
            assertTrue(state.unauthenticated)
            assertNull(storage.stored)

            viewModel.resetSession()
            assertEquals(ChatUiState(), viewModel.uiState.value)
            storage.stored = otherDeviceId
            viewModel.onSessionPaired(otherDeviceId, 2)
            viewModel.onInputChanged("Depois do pareamento")
            viewModel.send()
            runCurrent()
            waitForIo(executor)
            runCurrent()

            assertEquals(2, api.calls.size)
            assertEquals(otherDeviceId, api.calls[1].deviceId)
        } finally {
            release.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `falha total de clear mantem sessao bloqueada em memoria`() = runTest(testDispatcher) {
        storage.clearResult = false
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        var state = viewModel.uiState.value
        assertFalse(state.invalidationPending)
        assertTrue(state.unauthenticated)
        assertEquals(deviceId, storage.stored)

        viewModel.resetSession()
        viewModel.onInputChanged("Outra")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(1, api.calls.size)
        state = viewModel.uiState.value
        assertTrue(state.messages.isEmpty())
    }

    @Test
    fun `cancelamento da persistencia libera apos o fim do io sem reativar sessao antiga`() = runTest(testDispatcher) {
        storage.throwOnClear = CancellationException(marker)
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão nova")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        // O IO já terminou: libera a recuperação, mas não reativa a sessão antiga.
        var state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)

        viewModel.resetSession()
        assertEquals(ChatUiState(), viewModel.uiState.value)
        viewModel.onInputChanged("Antes de parear")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(1, api.calls.size)

        storage.stored = otherDeviceId
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Depois do pareamento")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(2, api.calls.size)
        assertEquals(otherDeviceId, api.calls[1].deviceId)
        state = viewModel.uiState.value
        assertFalse(state.unauthenticated)
    }

    @Test
    fun `cancelamento do escopo durante o clear so libera depois do io terminar e mantem sessao antiga bloqueada`() = runTest(testDispatcher) {
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        storage.beforeClear = {
            entered.countDown()
            release.await(5, TimeUnit.SECONDS)
        }
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val executor = java.util.concurrent.Executors.newSingleThreadExecutor()
        val ioDispatcher = executor.asCoroutineDispatcher()
        try {
            val viewModel = ChatViewModel(
                api = api,
                deviceIdStorage = storage,
                ioDispatcher = ioDispatcher,
                requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
            )
            viewModel.onSessionPaired(deviceId, 1)
            viewModel.onInputChanged("Mensagem")
            viewModel.send()
            runCurrent()
            waitForIo(executor)
            runCurrent()
            runCurrent()
            assertTrue(entered.await(5, TimeUnit.SECONDS))

            // Cancela o escopo enquanto o clear ainda está em andamento.
            viewModel.viewModelScope.cancel()
            runCurrent()

            var state = viewModel.uiState.value
            assertTrue(state.unauthenticated)
            assertTrue(state.invalidationPending)
            viewModel.resetSession()
            viewModel.onSessionPaired(otherDeviceId, 2)
            state = viewModel.uiState.value
            assertTrue(state.unauthenticated)
            assertTrue(state.invalidationPending)
            assertEquals(1, api.calls.size)

            release.countDown()
            waitForIo(executor)
            runCurrent()

            state = viewModel.uiState.value
            assertFalse(state.invalidationPending)
            assertTrue(state.unauthenticated)
            assertNull(storage.stored)

            viewModel.resetSession()
            assertEquals(ChatUiState(), viewModel.uiState.value)
        } finally {
            release.countDown()
            executor.shutdownNow()
        }
    }

    @Test
    fun `cancelamento do escopo antes do inicio do io ainda executa clear e libera apos terminar`() = runTest(testDispatcher) {
        val queuedIo = ArrayDeque<Runnable>()
        val manualIoDispatcher = object : CoroutineDispatcher() {
            override fun dispatch(context: kotlin.coroutines.CoroutineContext, block: Runnable) {
                queuedIo.addLast(block)
            }
        }
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = ChatViewModel(
            api = api,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        )
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        runCurrent()

        // Executa somente a chamada de chat no IO; o resultado volta para a Main e agenda persistInvalidation.
        assertEquals(1, queuedIo.size)
        queuedIo.removeFirst().run()
        runCurrent()

        // Antes de o IO de persistência começar, o storage compartilhado já está invalidado em memória.
        assertNull(storage.load())
        assertEquals(0, storage.clearCalls)
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertTrue(viewModel.uiState.value.invalidationPending)
        assertEquals(1, queuedIo.size)

        // Cancela o viewModelScope antes de a tarefa de IO iniciar.
        viewModel.viewModelScope.cancel()
        runCurrent()
        assertEquals(0, storage.clearCalls)
        assertTrue(viewModel.uiState.value.invalidationPending)

        // Drena a fila de IO: NonCancellable garante a execução do persistInvalidation.
        while (queuedIo.isNotEmpty()) {
            queuedIo.removeFirst().run()
            runCurrent()
        }

        val state = viewModel.uiState.value
        assertEquals(1, storage.clearCalls)
        assertNull(storage.stored)
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
    }

    @Test
    fun `401 atrasado de sessao antiga nao invalida sessao nova no armazenamento compartilhado`() = runTest(testDispatcher) {
        val queuedIo = ArrayDeque<Runnable>()
        val manualIoDispatcher = object : CoroutineDispatcher() {
            override fun dispatch(context: kotlin.coroutines.CoroutineContext, block: Runnable) {
                queuedIo.addLast(block)
            }
        }
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val oldViewModel = ChatViewModel(
            api = api,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        )
        oldViewModel.onSessionPaired(deviceId, 1)
        oldViewModel.onInputChanged("Mensagem antiga")
        oldViewModel.send()
        runCurrent()

        // Antes de o 401 da sessão antiga retornar, uma nova sessão já foi salva no storage compartilhado.
        assertTrue(storage.save(otherDeviceId))
        assertEquals(otherDeviceId, storage.load())

        // Agora o 401 atrasado da sessão antiga conclui.
        while (queuedIo.isNotEmpty()) {
            queuedIo.removeFirst().run()
            runCurrent()
        }

        // O ViewModel antigo fica bloqueado, mas o armazenamento compartilhado preserva a sessão nova.
        val oldState = oldViewModel.uiState.value
        assertTrue(oldState.unauthenticated)
        assertFalse(oldState.invalidationPending)
        assertEquals(0, storage.clearCalls)
        assertEquals(otherDeviceId, storage.stored)
        assertEquals(otherDeviceId, storage.load())
    }

    @Test
    fun `excecao em beginInvalidation bloqueia sessao em memoria sem vazar detalhe`() = runTest(testDispatcher) {
        storage.throwOnBeginInvalidation = IllegalStateException(marker)
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertNull(state.errorMessage)
        assertEquals(0, storage.clearCalls)

        viewModel.resetSession()
        viewModel.onInputChanged("Depois da falha")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(1, api.calls.size)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
    }

    @Test
    fun `duas invalidacoes seguidas por 401 bloqueiam geracoes antigas e permitem terceiro pareamento`() = runTest(testDispatcher) {
        val thirdDeviceId = "44444444-4444-4444-8444-444444444444"
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão 3")))
        val viewModel = newViewModel()

        // 1ª invalidação por 401 na sessão (deviceId, 1).
        viewModel.onInputChanged("Primeira sessão")
        viewModel.send()
        advanceUntilIdle()
        val firstRequestId = api.calls[0].requestId

        var state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertNull(storage.stored)
        assertEquals(1, storage.clearCalls)
        assertTrue(state.messages.isEmpty())
        assertEquals("", state.input)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.isLoading)

        // Re-pareamento e 2ª invalidação seguida por 401 na sessão (otherDeviceId, 2).
        viewModel.resetSession()
        assertTrue(storage.save(otherDeviceId))
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Segunda sessão")
        viewModel.send()
        advanceUntilIdle()
        val secondRequestId = api.calls[1].requestId

        state = viewModel.uiState.value
        assertNotEquals(firstRequestId, secondRequestId)
        assertEquals(otherDeviceId, api.calls[1].deviceId)
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertNull(storage.stored)
        assertNull(storage.load())
        assertEquals(2, storage.clearCalls)
        assertTrue(state.messages.isEmpty())
        assertEquals("", state.input)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.isLoading)

        // Nem resetSession nem repetição de qualquer uma das gerações invalidadas libera envio,
        // mesmo com o device_id correspondente presente no storage (DSI-01).
        viewModel.resetSession()

        // Geração 1 rejeitada com deviceId presente no storage.
        assertTrue(storage.save(deviceId))
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Bloqueada gen 1")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(2, storage.clearCalls)
        assertEquals(deviceId, storage.load())
        assertFalse(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals("", viewModel.uiState.value.input)
        assertNull(viewModel.uiState.value.errorMessage)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)

        // Geração 2 rejeitada com otherDeviceId presente no storage.
        assertTrue(storage.save(otherDeviceId))
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Bloqueada gen 2")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(2, storage.clearCalls)
        assertEquals(otherDeviceId, storage.load())
        assertFalse(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals("", viewModel.uiState.value.input)
        assertNull(viewModel.uiState.value.errorMessage)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)

        // Controle: somente um terceiro pareamento válido libera o envio.
        assertTrue(storage.save(thirdDeviceId))
        viewModel.onSessionPaired(thirdDeviceId, 3)
        viewModel.onInputChanged("Terceira sessão")
        viewModel.send()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(3, api.calls.size)
        assertEquals(thirdDeviceId, api.calls[2].deviceId)
        assertNotEquals(firstRequestId, api.calls[2].requestId)
        assertNotEquals(secondRequestId, api.calls[2].requestId)
        assertEquals(
            listOf(true to "Terceira sessão", false to "Sessão 3"),
            messagesOf(state),
        )
        assertFalse(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
    }

    @Test
    fun `duas invalidacoes seguidas no mesmo storage compartilhado drenam antiga e recente separadamente`() =
        verifySharedStorageDoubleInvalidation(drainNewestFirst = false)

    @Test
    fun `duas invalidacoes seguidas no mesmo storage compartilhado em ordem inversa nao limpam duas vezes`() =
        verifySharedStorageDoubleInvalidation(drainNewestFirst = true)

    private fun verifySharedStorageDoubleInvalidation(drainNewestFirst: Boolean) = runTest(testDispatcher) {
        val queuedIo = ArrayDeque<Runnable>()
        val manualIoDispatcher = object : CoroutineDispatcher() {
            override fun dispatch(context: kotlin.coroutines.CoroutineContext, block: Runnable) {
                queuedIo.addLast(block)
            }
        }
        val apiA = FakeChatApi().apply {
            results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        }
        val apiB = FakeChatApi().apply {
            results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        }
        val vmA = ChatViewModel(
            api = apiA,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        ).apply { onSessionPaired(deviceId, 1) }
        val vmB = ChatViewModel(
            api = apiB,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        ).apply { onSessionPaired(deviceId, 1) }

        vmA.onInputChanged("Mensagem A")
        vmA.send()
        vmB.onInputChanged("Mensagem B")
        vmB.send()
        runCurrent()
        assertEquals(2, queuedIo.size)

        // 1º 401: invalida em memória antes da persistência em IO.
        queuedIo.removeFirst().run()
        runCurrent()
        assertNull(storage.load())
        assertEquals(0, storage.clearCalls)
        assertTrue(vmA.uiState.value.unauthenticated)
        assertTrue(vmA.uiState.value.invalidationPending)

        // 2º 401 seguido antes de drenar a persistência do 1º.
        queuedIo.removeFirst().run()
        runCurrent()
        assertNull(storage.load())
        assertEquals(0, storage.clearCalls)
        assertTrue(vmB.uiState.value.unauthenticated)
        assertTrue(vmB.uiState.value.invalidationPending)
        assertEquals(2, queuedIo.size)

        if (!drainNewestFirst) {
            // Ordem direta (DSI-02): persist1 (antiga) é superada e não limpa.
            queuedIo.removeFirst().run()
            runCurrent()
            assertEquals(1, queuedIo.size)
            assertEquals(0, storage.clearCalls)
            assertEquals(deviceId, storage.stored)
            assertNull(storage.load())
            assertTrue(vmA.uiState.value.unauthenticated)
            // Comportamento atual do ViewModel (retorno da persistência é ignorado),
            // não requisito; rever este teste se esse comportamento mudar de propósito.
            assertFalse(vmA.uiState.value.invalidationPending)
            assertTrue(vmB.uiState.value.unauthenticated)
            assertTrue(vmB.uiState.value.invalidationPending)

            // persist2 (recente) realiza a única limpeza.
            queuedIo.removeFirst().run()
            runCurrent()
            assertTrue(queuedIo.isEmpty())
            assertEquals(1, storage.clearCalls)
            assertNull(storage.stored)
            assertNull(storage.load())
        } else {
            // Ordem inversa: persist2 (recente) limpa o storage primeiro.
            queuedIo.removeLast().run()
            runCurrent()
            assertEquals(1, queuedIo.size)
            assertEquals(1, storage.clearCalls)
            assertNull(storage.stored)
            assertNull(storage.load())
            assertTrue(vmB.uiState.value.unauthenticated)
            assertFalse(vmB.uiState.value.invalidationPending)
            assertTrue(vmA.uiState.value.unauthenticated)
            assertTrue(vmA.uiState.value.invalidationPending)

            // persist1 (antiga) é superada e não gera segunda limpeza.
            queuedIo.removeFirst().run()
            runCurrent()
            assertTrue(queuedIo.isEmpty())
            assertEquals(1, storage.clearCalls)
            assertNull(storage.stored)
            assertNull(storage.load())
        }

        for (state in listOf(vmA.uiState.value, vmB.uiState.value)) {
            assertTrue(state.unauthenticated)
            assertFalse(state.invalidationPending)
            assertTrue(state.messages.isEmpty())
            assertEquals("", state.input)
            assertNull(state.errorMessage)
            assertFalse(state.canResend)
            assertFalse(state.isLoading)
        }

        // resetSession() não libera envio em nenhum dos ViewModels.
        vmA.resetSession()
        vmA.onInputChanged("Tentativa A")
        vmA.send()
        vmA.resend()
        vmB.resetSession()
        vmB.onInputChanged("Tentativa B")
        vmB.send()
        vmB.resend()
        advanceUntilIdle()

        assertTrue(queuedIo.isEmpty())
        assertEquals(1, apiA.calls.size)
        assertEquals(1, apiB.calls.size)
        assertTrue(vmA.uiState.value.messages.isEmpty())
        assertTrue(vmB.uiState.value.messages.isEmpty())
    }

    @Test
    fun `duas invalidacoes seguidas com persistencia FAILED bloqueiam geracoes antigas e permitem recuperacao`() = runTest(testDispatcher) {
        val thirdDeviceId = "44444444-4444-4444-8444-444444444444"
        storage.clearResult = false
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Sessão 3")))
        val viewModel = newViewModel()

        // 1º 401 com persistência FAILED: clearCalls avança, mas deviceId permanece em storage.stored.
        viewModel.onInputChanged("Primeira sessão")
        viewModel.send()
        advanceUntilIdle()
        val firstRequestId = api.calls[0].requestId

        var state = viewModel.uiState.value
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertEquals(1, storage.clearCalls)
        assertEquals(deviceId, storage.stored)
        assertNull(storage.load())
        assertTrue(state.messages.isEmpty())
        assertEquals("", state.input)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.isLoading)

        // Geração 1 rejeitada após 1º FAILED com deviceId restaurado no storage (sem falso positivo).
        viewModel.resetSession()
        assertTrue(storage.save(deviceId))
        assertEquals(deviceId, storage.load())
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Bloqueada gen 1 apos primeiro FAILED")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(1, api.calls.size)
        assertEquals(1, storage.clearCalls)
        assertEquals(deviceId, storage.load())
        assertFalse(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals("", viewModel.uiState.value.input)
        assertNull(viewModel.uiState.value.errorMessage)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)

        // Recuperação no 2º pareamento seguida de 2º 401 com persistência FAILED.
        assertTrue(storage.save(otherDeviceId))
        assertEquals(otherDeviceId, storage.load())
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Segunda sessão")
        viewModel.send()
        advanceUntilIdle()
        val secondRequestId = api.calls[1].requestId

        state = viewModel.uiState.value
        assertNotEquals(firstRequestId, secondRequestId)
        assertEquals(otherDeviceId, api.calls[1].deviceId)
        assertTrue(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertEquals(2, storage.clearCalls)
        assertEquals(otherDeviceId, storage.stored)
        assertNull(storage.load())
        assertTrue(state.messages.isEmpty())
        assertEquals("", state.input)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
        assertFalse(state.isLoading)

        // Gerações 1 e 2 rejeitadas após 2º FAILED, cada uma com seu device_id restaurado.
        viewModel.resetSession()

        assertTrue(storage.save(deviceId))
        assertEquals(deviceId, storage.load())
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Bloqueada gen 1")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(2, storage.clearCalls)
        assertEquals(deviceId, storage.load())
        assertFalse(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals("", viewModel.uiState.value.input)
        assertNull(viewModel.uiState.value.errorMessage)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)

        assertTrue(storage.save(otherDeviceId))
        assertEquals(otherDeviceId, storage.load())
        viewModel.onSessionPaired(otherDeviceId, 2)
        viewModel.onInputChanged("Bloqueada gen 2")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        assertEquals(2, api.calls.size)
        assertEquals(2, storage.clearCalls)
        assertEquals(otherDeviceId, storage.load())
        assertFalse(viewModel.uiState.value.unauthenticated)
        assertFalse(viewModel.uiState.value.invalidationPending)
        assertEquals("", viewModel.uiState.value.input)
        assertNull(viewModel.uiState.value.errorMessage)
        assertTrue(viewModel.uiState.value.messages.isEmpty())
        assertFalse(viewModel.uiState.value.isLoading)

        // Controle: somente um terceiro pareamento válido libera o envio.
        assertTrue(storage.save(thirdDeviceId))
        assertEquals(thirdDeviceId, storage.load())
        viewModel.onSessionPaired(thirdDeviceId, 3)
        viewModel.onInputChanged("Terceira sessão")
        viewModel.send()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(3, api.calls.size)
        assertEquals(2, storage.clearCalls)
        assertEquals(thirdDeviceId, api.calls[2].deviceId)
        assertNotEquals(firstRequestId, api.calls[2].requestId)
        assertNotEquals(secondRequestId, api.calls[2].requestId)
        assertEquals(
            listOf(true to "Terceira sessão", false to "Sessão 3"),
            messagesOf(state),
        )
        assertFalse(state.unauthenticated)
        assertFalse(state.invalidationPending)
        assertNull(state.errorMessage)
        assertFalse(state.canResend)
    }

    @Test
    fun `duas invalidacoes seguidas no mesmo storage compartilhado com persistencia FAILED drenam separadamente`() =
        verifySharedStorageDoubleInvalidationWithFailedPersistence(drainNewestFirst = false)

    @Test
    fun `duas invalidacoes seguidas no mesmo storage compartilhado com persistencia FAILED em ordem inversa nao retentam`() =
        verifySharedStorageDoubleInvalidationWithFailedPersistence(drainNewestFirst = true)

    private fun verifySharedStorageDoubleInvalidationWithFailedPersistence(
        drainNewestFirst: Boolean,
    ) = runTest(testDispatcher) {
        storage.clearResult = false
        val queuedIo = ArrayDeque<Runnable>()
        val manualIoDispatcher = object : CoroutineDispatcher() {
            override fun dispatch(context: kotlin.coroutines.CoroutineContext, block: Runnable) {
                queuedIo.addLast(block)
            }
        }
        val apiA = FakeChatApi().apply {
            results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        }
        val apiB = FakeChatApi().apply {
            results.add(ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker))
        }
        val vmA = ChatViewModel(
            api = apiA,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        ).apply { onSessionPaired(deviceId, 1) }
        val vmB = ChatViewModel(
            api = apiB,
            deviceIdStorage = storage,
            ioDispatcher = manualIoDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        ).apply { onSessionPaired(deviceId, 1) }

        vmA.onInputChanged("Mensagem A")
        vmA.send()
        vmB.onInputChanged("Mensagem B")
        vmB.send()
        runCurrent()
        assertEquals(2, queuedIo.size)

        // 1º 401: invalida em memória antes da persistência em IO.
        queuedIo.removeFirst().run()
        runCurrent()
        assertNull(storage.load())
        assertEquals(0, storage.clearCalls)
        assertEquals(deviceId, storage.stored)
        assertTrue(vmA.uiState.value.unauthenticated)
        assertTrue(vmA.uiState.value.invalidationPending)

        // 2º 401 seguido antes de drenar a persistência do 1º.
        queuedIo.removeFirst().run()
        runCurrent()
        assertNull(storage.load())
        assertEquals(0, storage.clearCalls)
        assertEquals(deviceId, storage.stored)
        assertTrue(vmB.uiState.value.unauthenticated)
        assertTrue(vmB.uiState.value.invalidationPending)
        assertEquals(2, queuedIo.size)

        if (!drainNewestFirst) {
            // Ordem direta: persist1 (antiga) é superada e não tenta limpar.
            queuedIo.removeFirst().run()
            runCurrent()
            assertEquals(1, queuedIo.size)
            assertEquals(0, storage.clearCalls)
            assertEquals(deviceId, storage.stored)
            assertNull(storage.load())
            assertTrue(vmA.uiState.value.unauthenticated)
            // Comportamento atual do ViewModel (retorno da persistência é ignorado),
            // não requisito; rever este teste se esse comportamento mudar de propósito.
            assertFalse(vmA.uiState.value.invalidationPending)
            assertTrue(vmB.uiState.value.unauthenticated)
            assertTrue(vmB.uiState.value.invalidationPending)

            // persist2 (recente) falha: clearCalls == 1 E deviceId permanece em storage.stored.
            queuedIo.removeFirst().run()
            runCurrent()
            assertTrue(queuedIo.isEmpty())
            assertEquals(1, storage.clearCalls)
            assertEquals(deviceId, storage.stored)
            assertNull(storage.load())
        } else {
            // Ordem inversa: persist2 (recente) falha primeiro sem apagar storage.stored.
            queuedIo.removeLast().run()
            runCurrent()
            assertEquals(1, queuedIo.size)
            assertEquals(1, storage.clearCalls)
            assertEquals(deviceId, storage.stored)
            assertNull(storage.load())
            assertTrue(vmB.uiState.value.unauthenticated)
            assertFalse(vmB.uiState.value.invalidationPending)
            assertTrue(vmA.uiState.value.unauthenticated)
            assertTrue(vmA.uiState.value.invalidationPending)

            // persist1 (antiga) é superada e não gera nova tentativa.
            queuedIo.removeFirst().run()
            runCurrent()
            assertTrue(queuedIo.isEmpty())
            assertEquals(1, storage.clearCalls)
            assertEquals(deviceId, storage.stored)
            assertNull(storage.load())
        }

        for (state in listOf(vmA.uiState.value, vmB.uiState.value)) {
            assertTrue(state.unauthenticated)
            assertFalse(state.invalidationPending)
            assertTrue(state.messages.isEmpty())
            assertEquals("", state.input)
            assertNull(state.errorMessage)
            assertFalse(state.canResend)
            assertFalse(state.isLoading)
        }

        // resetSession() + deviceId restaurado no storage não liberam geração 1 em nenhum ViewModel.
        vmA.resetSession()
        vmB.resetSession()
        assertTrue(storage.save(deviceId))
        assertEquals(deviceId, storage.load())
        vmA.onSessionPaired(deviceId, 1)
        vmA.onInputChanged("Tentativa A")
        vmA.send()
        vmA.resend()
        vmB.onSessionPaired(deviceId, 1)
        vmB.onInputChanged("Tentativa B")
        vmB.send()
        vmB.resend()
        advanceUntilIdle()

        assertTrue(queuedIo.isEmpty())
        assertEquals(1, apiA.calls.size)
        assertEquals(1, apiB.calls.size)
        assertEquals(1, storage.clearCalls)
        assertEquals(deviceId, storage.load())
        for (state in listOf(vmA.uiState.value, vmB.uiState.value)) {
            assertFalse(state.unauthenticated)
            assertFalse(state.invalidationPending)
            assertEquals("", state.input)
            assertNull(state.errorMessage)
            assertTrue(state.messages.isEmpty())
            assertFalse(state.isLoading)
        }
    }

    @Test
    fun `envio e reenvio antes de ativar a sessao nao chamam a api`() = runTest(testDispatcher) {
        val viewModel = ChatViewModel(
            api = api,
            deviceIdStorage = storage,
            ioDispatcher = testDispatcher,
            requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
        )
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        viewModel.onInputChanged("Outra mensagem")
        viewModel.send()
        viewModel.resend()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(0, api.calls.size)
        assertTrue(state.messages.isEmpty())
        assertFalse(state.isLoading)
        assertFalse(state.canResend)
        assertNull(state.errorMessage)

        // Só depois de onSessionPaired() o envio funciona.
        api.results.add(ElionOutcome.Success(ChatReply("Resposta")))
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Liberada")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(1, api.calls.size)
        assertEquals(listOf(true to "Liberada", false to "Resposta"), messagesOf(viewModel.uiState.value))
    }

    @Test
    fun `mesma geracao com device id diferente e rejeitada`() = runTest(testDispatcher) {
        api.results.add(ElionOutcome.Failure(ElionErrorKind.SERVICE_UNAVAILABLE, marker))
        api.results.add(ElionOutcome.Success(ChatReply("Resposta")))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()
        val pendingRequestId = api.calls[0].requestId

        viewModel.onSessionPaired(otherDeviceId, 1)

        var state = viewModel.uiState.value
        assertEquals(listOf(true to "Mensagem"), messagesOf(state))
        assertTrue(state.canResend)
        assertFalse(state.unauthenticated)

        viewModel.resend()
        advanceUntilIdle()

        state = viewModel.uiState.value
        assertEquals(2, api.calls.size)
        assertEquals(deviceId, api.calls[1].deviceId)
        assertEquals(pendingRequestId, api.calls[1].requestId)
        assertEquals(listOf(true to "Mensagem", false to "Resposta"), messagesOf(state))
    }

    @Test
    fun `divergencia de device id bloqueia o envio sem chamar a api`() = runTest(testDispatcher) {
        val viewModel = newViewModel()
        viewModel.onSessionPaired(deviceId, 5)
        storage.stored = otherDeviceId

        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(0, api.calls.size)
        assertTrue(state.unauthenticated)
        assertTrue(state.messages.isEmpty())
        assertFalse(state.isLoading)
        assertNull(state.errorMessage)

        // Continua bloqueada até um novo pareamento com a identidade do armazenamento.
        viewModel.resetSession()
        viewModel.onInputChanged("Outra mensagem")
        viewModel.send()
        advanceUntilIdle()
        assertEquals(0, api.calls.size)
    }

    @Test
    fun `device id ausente ou invalido invalida a sessao sem chamar a rede`() = runTest(testDispatcher) {
        storage.stored = marker
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        assertEquals(0, api.calls.size)
        assertTrue(viewModel.uiState.value.unauthenticated)
        assertNull(viewModel.uiState.value.errorMessage)
    }

    @Test
    fun `erros HTTP usam mensagem estatica sem vazar detalhe`() = runTest(testDispatcher) {
        val kinds = listOf(
            ElionErrorKind.INVALID_REQUEST,
            ElionErrorKind.CONFLICT,
            ElionErrorKind.RATE_LIMITED,
            ElionErrorKind.PAYLOAD_TOO_LARGE,
            ElionErrorKind.PROVIDER_UNAVAILABLE,
            ElionErrorKind.SERVICE_UNAVAILABLE,
            ElionErrorKind.SERVER_ERROR,
            ElionErrorKind.INVALID_RESPONSE,
        )
        for (kind in kinds) {
            val localApi = FakeChatApi().apply {
                results.add(ElionOutcome.Failure(kind, marker))
            }
            val viewModel = ChatViewModel(localApi, FakeDeviceIdStorage(deviceId), testDispatcher).apply {
                onSessionPaired(deviceId, 1)
            }
            viewModel.onInputChanged("Mensagem")
            viewModel.send()
            advanceUntilIdle()

            assertEquals(genericMessage(kind), viewModel.uiState.value.errorMessage)
            assertFalse(viewModel.uiState.value.errorMessage!!.contains(marker))
            assertFalse(viewModel.uiState.value.unauthenticated)
        }
    }

    @Test
    fun `excecao inesperada vira mensagem estatica e permite reenvio`() = runTest(testDispatcher) {
        api.results.add(IllegalStateException(marker))
        val viewModel = newViewModel()
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertEquals(genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE), state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertTrue(state.canResend)
        assertEquals(listOf(true to "Mensagem"), messagesOf(state))
    }

    @Test
    fun `chamada de rede roda no dispatcher de IO informado`() = runTest(testDispatcher) {
        var dispatched = false
        val ioDispatcher = object : kotlinx.coroutines.CoroutineDispatcher() {
            override fun dispatch(context: kotlin.coroutines.CoroutineContext, block: Runnable) {
                dispatched = true
                testDispatcher.dispatch(context, block)
            }
        }
        val viewModel = ChatViewModel(api, storage, ioDispatcher)
        viewModel.onSessionPaired(deviceId, 1)
        viewModel.onInputChanged("Mensagem")
        viewModel.send()
        advanceUntilIdle()

        assertTrue(dispatched)
        assertEquals(1, api.calls.size)
    }

    private fun waitForIo(executor: java.util.concurrent.Executor) {
        val done = CountDownLatch(1)
        executor.execute { done.countDown() }
        assertTrue(done.await(5, TimeUnit.SECONDS))
    }

    private fun newViewModel(): ChatViewModel = ChatViewModel(
        api = api,
        deviceIdStorage = storage,
        ioDispatcher = testDispatcher,
        requestIdFactory = { "22222222-2222-4222-8222-${nextId().toString().padStart(12, '0')}" },
    ).apply { onSessionPaired(deviceId, 1) }

    private val idCounter = AtomicInteger(0)
    private fun nextId(): Int = idCounter.incrementAndGet()

    private fun messagesOf(state: ChatUiState): List<Pair<Boolean, String>> =
        state.messages.map { it.fromUser to it.text }

    private data class Call(val deviceId: String, val requestId: String, val message: String)

        private class FakeChatApi : ElionChatApi {
        val results = ArrayDeque<Any>()
        val calls = mutableListOf<Call>()
        @Volatile
        var onChat: () -> Unit = {}
        @Volatile
        var beforeReturn: (() -> Unit)? = null
        @Volatile
        var returned = 0

        override fun chat(deviceId: String, requestId: String, message: String): ElionOutcome<ChatReply> {
            synchronized(calls) {
                calls.add(Call(deviceId, requestId, message))
            }
            onChat()
            beforeReturn?.invoke()
            val next = synchronized(results) {
                results.removeFirstOrNull()
            } ?: ElionOutcome.Failure(ElionErrorKind.SERVER_ERROR, "padrão")
            returned++
            when (next) {
                is CancellationException -> throw next
                is RuntimeException -> throw next
                is ElionOutcome<*> -> @Suppress("UNCHECKED_CAST") return next as ElionOutcome<ChatReply>
                else -> throw IllegalStateException("resultado inválido")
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

        @Volatile
        var throwOnClear: RuntimeException? = null
        @Volatile
        var throwOnLoad: RuntimeException? = null
        @Volatile
        var throwOnBeginInvalidation: RuntimeException? = null
        @Volatile
        var clearResult = true
        @Volatile
        var beforeClear: (() -> Unit)? = null

        override fun load(): String? {
            throwOnLoad?.let { throw it }
            return synchronized(lock) {
                if (invalidatedInMemory) null else stored
            }
        }

        override fun save(deviceId: String): Boolean {
            synchronized(lock) {
                version++
                stored = deviceId
                invalidatedInMemory = false
            }
            return true
        }

        override fun beginInvalidation(expectedDeviceId: String?): Long? {
            throwOnBeginInvalidation?.let { throw it }
            return synchronized(lock) {
                if (expectedDeviceId != null && !invalidatedInMemory && stored != null && stored != expectedDeviceId) {
                    return null
                }
                invalidatedInMemory = true
                ++version
            }
        }

        override fun persistInvalidation(token: Long): InvalidationPersistenceResult {
            synchronized(lock) {
                if (token != version) return InvalidationPersistenceResult.SUPERSEDED
            }
            clearCalls++
            beforeClear?.invoke()
            throwOnClear?.let { throw it }
            return synchronized(lock) {
                if (token != version) return InvalidationPersistenceResult.SUPERSEDED
                if (clearResult) {
                    stored = null
                    InvalidationPersistenceResult.PERSISTED
                } else {
                    InvalidationPersistenceResult.FAILED
                }
            }
        }

        override fun clear(): Boolean {
            val token = beginInvalidation(null) ?: return false
            return persistInvalidation(token) == InvalidationPersistenceResult.PERSISTED
        }
    }
}
