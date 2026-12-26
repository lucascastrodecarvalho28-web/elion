package com.elion.app.ui.pairing

import com.elion.app.data.DeviceIdStorage
import com.elion.app.data.InvalidationPersistenceResult
import com.elion.app.network.ElionPairingApi
import com.elion.app.protocol.AuthChallenge
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.PairingSuccess
import com.elion.app.protocol.genericMessage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

@OptIn(ExperimentalCoroutinesApi::class)
class PairingViewModelTest {
    private val deviceId = "11111111-1111-4111-8111-111111111111"
    private val nonce = "0123456789abcdef".repeat(4)
    private val marker = "B4_MARKER_SECRETO"
    private val validCode = "ABCD-EFGH-IJKL-MNOP"

    private lateinit var testDispatcher: TestDispatcher
    private lateinit var api: FakePairingApi
    private lateinit var storage: FakeDeviceIdStorage

    @Before
    fun setUp() {
        testDispatcher = StandardTestDispatcher()
        Dispatchers.setMain(testDispatcher)
        api = FakePairingApi(
            challengeResult = ElionOutcome.Success(AuthChallenge(deviceId, nonce, 60)),
            pairResult = ElionOutcome.Success(PairingSuccess(deviceId)),
        )
        storage = FakeDeviceIdStorage()
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    @Test
    fun `ja pareado abre direto no chat sem chamar rede`() = runTest(testDispatcher) {
        storage.stored = deviceId
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state.isPaired)
        assertEquals(deviceId, state.pairedDeviceId)
        assertEquals(0, api.challengeCalls)
        assertEquals(0, api.pairCalls)
    }

    @Test
    fun `device id invalido salvo e ignorado`() = runTest(testDispatcher) {
        storage.stored = marker
        val viewModel = PairingViewModel(api, storage, testDispatcher)

        assertFalse(viewModel.uiState.value.isPaired)
        assertNull(viewModel.uiState.value.pairedDeviceId)
        assertEquals(0, api.challengeCalls)
        assertEquals(0, api.pairCalls)
    }

    @Test
    fun `codigos invalidos falham localmente antes da rede`() = runTest(testDispatcher) {
        val invalidCodes = listOf(
            "",
            "   ",
            "ABCD-EFGH-IJKL",
            "ABCDEFGHIJKLMNOP",
            "ABCD-EFGH-IJKL-MNO0",
            "ABCD-EFGH-IJKL-MNO1",
            "ABCD-EFGH-IJKL-MNO8",
            "ABCD-EFGH-IJKL-MNO9",
            "ABCD-EFGH-IJKL-MNOP-QRST",
            marker,
        )
        val viewModel = PairingViewModel(api, storage, testDispatcher)

        for (code in invalidCodes) {
            viewModel.onCodeChanged(code)
            viewModel.submitPairing()
            advanceUntilIdle()

            val state = viewModel.uiState.value
            assertFalse("código deveria falhar: $code", state.isPaired)
            assertFalse(state.isLoading)
            assertEquals(PairingViewModel.INVALID_CODE_MESSAGE, state.errorMessage)
            assertFalse(state.errorMessage!!.contains(marker))
        }
        assertEquals(0, api.challengeCalls)
        assertEquals(0, api.pairCalls)
        assertNull(storage.stored)
    }

    @Test
    fun `pareamento valido normaliza codigo salva device id e limpa codigo`() = runTest(testDispatcher) {
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged("  abcd-efgh-ijkl-mnop  ")
        viewModel.submitPairing()
        assertTrue(viewModel.uiState.value.isLoading)

        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertTrue(state.isPaired)
        assertEquals(deviceId, state.pairedDeviceId)
        assertEquals("", state.code)
        assertFalse(state.isLoading)
        assertNull(state.errorMessage)
        assertEquals(deviceId, storage.stored)
        assertEquals(1, api.challengeCalls)
        assertEquals(1, api.pairCalls)
        assertEquals(validCode, api.lastCode)
    }

    @Test
    fun `falha no desafio interrompe pareamento com mensagem estatica`() = runTest(testDispatcher) {
        api.challengeResult = ElionOutcome.Failure(ElionErrorKind.RATE_LIMITED, marker)
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertFalse(state.isLoading)
        assertEquals(genericMessage(ElionErrorKind.RATE_LIMITED), state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertEquals(1, api.challengeCalls)
        assertEquals(0, api.pairCalls)
        assertNull(storage.stored)
    }

    @Test
    fun `falha no pair nao salva device id e usa mensagem estatica`() = runTest(testDispatcher) {
        api.pairResult = ElionOutcome.Failure(ElionErrorKind.UNAUTHORIZED, marker)
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertFalse(state.isLoading)
        assertEquals(genericMessage(ElionErrorKind.UNAUTHORIZED), state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertEquals(1, api.challengeCalls)
        assertEquals(1, api.pairCalls)
        assertNull(storage.stored)
    }

    @Test
    fun `excecao inesperada vira mensagem estatica sem vazar detalhe`() = runTest(testDispatcher) {
        api.throwOnChallenge = IllegalStateException(marker)
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertFalse(state.isLoading)
        assertEquals(genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE), state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertNull(storage.stored)
    }

    @Test
    fun `falha ao salvar pareamento nao ativa sessao e mostra mensagem estatica`() = runTest(testDispatcher) {
        storage.saveResult = false
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertNull(state.pairedDeviceId)
        assertFalse(state.isLoading)
        assertEquals(PairingViewModel.SAVE_FAILED_MESSAGE, state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertEquals(1, storage.saveCalls)
        assertNull(storage.stored)
        assertEquals(1, api.pairCalls)
    }

    @Test
    fun `excecao ao salvar pareamento nao ativa sessao nem vaza detalhe`() = runTest(testDispatcher) {
        storage.throwOnSave = IllegalStateException(marker)
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertNull(state.pairedDeviceId)
        assertFalse(state.isLoading)
        assertEquals(PairingViewModel.SAVE_FAILED_MESSAGE, state.errorMessage)
        assertFalse(state.errorMessage!!.contains(marker))
        assertNull(storage.stored)
    }

    @Test
    fun `excecao ao carregar armazenamento abre no pareamento sem chamar rede`() = runTest(testDispatcher) {
        storage.throwOnLoad = IllegalStateException(marker)
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        advanceUntilIdle()

        val state = viewModel.uiState.value
        assertFalse(state.isPaired)
        assertNull(state.pairedDeviceId)
        assertNull(state.errorMessage)
        assertEquals(0, api.challengeCalls)
        assertEquals(0, api.pairCalls)
    }

    @Test
    fun `submissao dupla enquanto carrega dispara somente uma requisicao`() = runTest(testDispatcher) {
        val viewModel = PairingViewModel(api, storage, testDispatcher)
        viewModel.onCodeChanged(validCode)
        viewModel.submitPairing()
        viewModel.submitPairing()
        advanceUntilIdle()

        assertEquals(1, api.challengeCalls)
        assertEquals(1, api.pairCalls)
        assertTrue(viewModel.uiState.value.isPaired)
    }

    @Test
    fun `submissoes concorrentes iniciam somente um fluxo de pareamento`() = runTest(testDispatcher) {
        val workers = 8
        repeat(20) {
            val localApi = FakePairingApi(
                challengeResult = ElionOutcome.Success(AuthChallenge(deviceId, nonce, 60)),
                pairResult = ElionOutcome.Success(PairingSuccess(deviceId)),
            )
            val localStorage = FakeDeviceIdStorage()
            val viewModel = PairingViewModel(localApi, localStorage, testDispatcher)
            viewModel.onCodeChanged(validCode)

            val ready = CountDownLatch(workers)
            val start = CountDownLatch(1)
            val done = CountDownLatch(workers)

            val threads = List(workers) {
                Thread {
                    ready.countDown()
                    start.await()
                    viewModel.submitPairing()
                    done.countDown()
                }.apply { isDaemon = true }
            }
            threads.forEach { it.start() }
            assertTrue(ready.await(5, TimeUnit.SECONDS))
            start.countDown()
            assertTrue(done.await(5, TimeUnit.SECONDS))

            advanceUntilIdle()

            assertEquals(1, localApi.challengeCalls)
            assertEquals(1, localApi.pairCalls)
            assertTrue(viewModel.uiState.value.isPaired)
            assertEquals(deviceId, localStorage.stored)
        }
    }

    private class FakePairingApi(
        var challengeResult: ElionOutcome<AuthChallenge>,
        var pairResult: ElionOutcome<PairingSuccess>,
    ) : ElionPairingApi {
        private val challengeCallCount = AtomicInteger(0)
        private val pairCallCount = AtomicInteger(0)
        val challengeCalls: Int get() = challengeCallCount.get()
        val pairCalls: Int get() = pairCallCount.get()
        @Volatile
        var lastCode: String? = null
        @Volatile
        var throwOnChallenge: RuntimeException? = null

        override fun requestChallengeForPair(): ElionOutcome<AuthChallenge> {
            challengeCallCount.incrementAndGet()
            throwOnChallenge?.let { throw it }
            return challengeResult
        }

        override fun pair(code: String, challenge: AuthChallenge): ElionOutcome<PairingSuccess> {
            pairCallCount.incrementAndGet()
            lastCode = code
            return pairResult
        }
    }

    private class FakeDeviceIdStorage : DeviceIdStorage {
        private val lock = Any()
        private var version = 0L
        private var invalidatedInMemory = false
        var stored: String? = null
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
        var saveResult = true
        @Volatile
        var clearResult = true
        @Volatile
        var throwOnLoad: RuntimeException? = null
        @Volatile
        var throwOnSave: RuntimeException? = null
        @Volatile
        var saveCalls = 0

        override fun load(): String? {
            throwOnLoad?.let { throw it }
            return synchronized(lock) {
                if (invalidatedInMemory) null else stored
            }
        }

        override fun save(deviceId: String): Boolean {
            saveCalls++
            throwOnSave?.let { throw it }
            return synchronized(lock) {
                version++
                if (saveResult) {
                    stored = deviceId
                    invalidatedInMemory = false
                } else {
                    invalidatedInMemory = true
                }
                saveResult
            }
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
            if (clearResult) {
                stored = null
                InvalidationPersistenceResult.PERSISTED
            } else {
                InvalidationPersistenceResult.FAILED
            }
        }

        override fun clear(): Boolean {
            val token = beginInvalidation(null) ?: return false
            return persistInvalidation(token) == InvalidationPersistenceResult.PERSISTED
        }
    }
}
