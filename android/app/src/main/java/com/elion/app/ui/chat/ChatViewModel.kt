package com.elion.app.ui.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.elion.app.data.DeviceIdStorage
import com.elion.app.network.ElionChatApi
import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.ElionProtocol
import com.elion.app.protocol.genericMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.UUID

data class ChatMessage(
    val id: Long,
    val fromUser: Boolean,
    val text: String,
)

data class ChatUiState(
    val messages: List<ChatMessage> = emptyList(),
    val input: String = "",
    val isLoading: Boolean = false,
    val errorMessage: String? = null,
    val canResend: Boolean = false,
    val unauthenticated: Boolean = false,
    val invalidationPending: Boolean = false,
)

/**
 * Chat autenticado com idempotência. Mantém as mensagens só em memória, guarda o
 * request_id e o texto da mensagem pendente para reenvio com os mesmos bytes e
 * nunca cria outro request_id para a mesma mensagem pendente.
 *
 * Depois de um 401 a sessão fica bloqueada até um novo pareamento concluir com
 * sucesso ([onSessionPaired]). A limpeza visual ([resetSession]) não libera o envio.
 * A sessão de chat fica vinculada à identidade e à geração do pareamento.
 */
class ChatViewModel(
    private val api: ElionChatApi,
    private val deviceIdStorage: DeviceIdStorage,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
    private val requestIdFactory: () -> String = { UUID.randomUUID().toString() },
) : ViewModel() {

    private data class PendingMessage(val requestId: String, val text: String)

    private data class Attempt(
        val message: PendingMessage,
        val deviceId: String,
        val generation: Long,
    )

    private val lock = Any()
    private var pending: PendingMessage? = null
    private var sessionBlocked = false
    private var generation = 0L
    private var nextMessageId = 0L
    private var activeDeviceId: String? = null
    private var activeEventGeneration = Long.MIN_VALUE
    private var rejectedEventGeneration = Long.MIN_VALUE
    private var invalidationToken = 0L

    private val _uiState = MutableStateFlow(ChatUiState())
    val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()

    fun onInputChanged(value: String) {
        synchronized(lock) {
            val current = _uiState.value
            if (current.isLoading || current.unauthenticated || sessionBlocked) return
            _uiState.value = current.copy(input = value, errorMessage = null)
        }
    }

    fun send() = submit(usePending = false)

    fun resend() = submit(usePending = true)

    private fun submit(usePending: Boolean) {
        val attempt: Attempt
        synchronized(lock) {
            val current = _uiState.value
            if (current.isLoading || current.unauthenticated || sessionBlocked) return
            val text = if (usePending) pending?.text ?: return else current.input
            if (text.isBlank()) {
                _uiState.value = current.copy(errorMessage = EMPTY_MESSAGE)
                return
            }
            val deviceId = loadDeviceIdLocked()
            if (deviceId == null) {
                invalidateSessionLocked(expectedDeviceId = activeDeviceId)
                return
            }
            val boundDeviceId = activeDeviceId
            if (boundDeviceId == null) {
                // Sem sessão ativada por onSessionPaired(): não chama a rede.
                return
            }
            if (boundDeviceId != deviceId) {
                // Divergência entre a sessão e o armazenamento: bloqueia esta sessão
                // sem apagar uma identidade mais nova já salva no armazenamento.
                invalidateSessionLocked(expectedDeviceId = boundDeviceId)
                return
            }
            val existing = pending
            val message = if (existing != null && existing.text == text) {
                existing
            } else {
                val created = PendingMessage(requestIdFactory(), text)
                pending = created
                val userMessage = ChatMessage(id = nextMessageId++, fromUser = true, text = text)
                _uiState.value = current.copy(messages = current.messages + userMessage)
                created
            }
            _uiState.value = _uiState.value.copy(
                isLoading = true,
                errorMessage = null,
                canResend = false,
            )
            attempt = Attempt(message, deviceId, generation)
        }

        viewModelScope.launch {
            try {
                val outcome = withContext(ioDispatcher) {
                    api.chat(attempt.deviceId, attempt.message.requestId, attempt.message.text)
                }
                handleOutcome(attempt, outcome)
            } catch (cancelled: CancellationException) {
                synchronized(lock) {
                    if (isCurrentLocked(attempt)) {
                        _uiState.value = _uiState.value.copy(
                            isLoading = false,
                            canResend = pending != null,
                        )
                    }
                }
                throw cancelled
            } catch (_: Exception) {
                synchronized(lock) {
                    if (isCurrentLocked(attempt)) {
                        _uiState.value = _uiState.value.copy(
                            isLoading = false,
                            errorMessage = genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE),
                            canResend = pending != null,
                        )
                    }
                }
            }
        }
    }

    private fun loadDeviceIdLocked(): String? = try {
        deviceIdStorage.load()?.takeIf { ElionProtocol.isValidDeviceId(it) }
    } catch (_: Exception) {
        // Falha ao ler o armazenamento não vaza detalhe e invalida a sessão.
        null
    }

    private fun isCurrentLocked(attempt: Attempt): Boolean =
        !_uiState.value.unauthenticated &&
            !sessionBlocked &&
            attempt.generation == generation &&
            pending?.requestId == attempt.message.requestId

    private fun handleOutcome(attempt: Attempt, outcome: ElionOutcome<ChatReply>) {
        synchronized(lock) {
            if (_uiState.value.unauthenticated) return
            if (attempt.generation != generation || sessionBlocked) return
            if (pending?.requestId != attempt.message.requestId) return
            when (outcome) {
                is ElionOutcome.Success -> {
                    pending = null
                    val reply = ChatMessage(
                        id = nextMessageId++,
                        fromUser = false,
                        text = outcome.value.text,
                    )
                    _uiState.value = _uiState.value.copy(
                        messages = _uiState.value.messages + reply,
                        input = "",
                        isLoading = false,
                        errorMessage = null,
                        canResend = false,
                    )
                }
                is ElionOutcome.Failure -> {
                    if (outcome.kind == ElionErrorKind.UNAUTHORIZED) {
                        invalidateSessionLocked(expectedDeviceId = attempt.deviceId)
                    } else {
                        _uiState.value = _uiState.value.copy(
                            isLoading = false,
                            errorMessage = genericMessage(outcome.kind),
                            canResend = true,
                        )
                    }
                }
            }
        }
    }

    private fun invalidateSessionLocked(expectedDeviceId: String?) {
        sessionBlocked = true
        rejectedEventGeneration = maxOf(rejectedEventGeneration, activeEventGeneration)
        generation++
        pending = null
        val storageToken = try {
            deviceIdStorage.beginInvalidation(expectedDeviceId)
        } catch (_: Exception) {
            // Falha ao registrar a invalidação no armazenamento: bloqueia esta sessão
            // em memória sem vazar detalhes e sem chamar limpeza incondicional que
            // pudesse sobrescrever uma sessão mais nova.
            _uiState.value = ChatUiState(unauthenticated = true, invalidationPending = false)
            return
        }
        if (storageToken == null) {
            // Operação superada: outra sessão já está ativa ou sendo salva no armazenamento.
            _uiState.value = ChatUiState(unauthenticated = true, invalidationPending = false)
            return
        }
        val token = ++invalidationToken
        _uiState.value = ChatUiState(unauthenticated = true, invalidationPending = true)
        startInvalidationPersistenceLocked(token, storageToken)
    }

    /**
     * Persiste a invalidação no dispatcher de IO. O bloqueio em memória (local e
     * no armazenamento compartilhado) já foi aplicado antes do despacho.
     * Usa [CoroutineStart.UNDISPATCHED] com [NonCancellable] para que um
     * cancelamento do [viewModelScope] antes ou durante o IO não aborte a
     * persistência. Uma conclusão atrasada não altera o estado e o cancelamento
     * continua sendo propagado no fim.
     */
    private fun startInvalidationPersistenceLocked(token: Long, storageToken: Long) {
        viewModelScope.launch(start = CoroutineStart.UNDISPATCHED) {
            var cancellation: CancellationException? = null
            try {
                withContext(NonCancellable + ioDispatcher) {
                    deviceIdStorage.persistInvalidation(storageToken)
                }
            } catch (cancelled: CancellationException) {
                cancellation = cancelled
            } catch (_: Exception) {
                // Falha na limpeza não devolve a sessão nem vaza detalhes.
            }
            // O withContext só retorna (ou lança) depois que o bloco de IO
            // terminou; em cancelamento, a gravação já não está em andamento.
            synchronized(lock) {
                if (token == invalidationToken && sessionBlocked && _uiState.value.unauthenticated) {
                    _uiState.value = _uiState.value.copy(invalidationPending = false)
                }
            }
            cancellation?.let { throw it }
            coroutineContext.ensureActive()
        }
    }

    /**
     * Limpa todo o estado visual. Não libera a sessão e não contorna uma
     * invalidação ainda pendente de persistência.
     */
    fun resetSession() {
        synchronized(lock) {
            if (_uiState.value.invalidationPending) return
            generation++
            pending = null
            _uiState.value = ChatUiState()
        }
    }

    /**
     * Libera o envio quando um novo pareamento conclui com sucesso. Repetir a
     * ativação da mesma sessão (recomposição ou recriação da Activity) não apaga
     * mensagens, request_id pendente nem carregamento. Um evento antigo não
     * reativa uma sessão invalidada.
     */
    fun onSessionPaired(deviceId: String, eventGeneration: Long) {
        if (!ElionProtocol.isValidDeviceId(deviceId)) return
        synchronized(lock) {
            if (_uiState.value.invalidationPending) return
            if (eventGeneration < activeEventGeneration) return
            if (eventGeneration == activeEventGeneration) {
                // Mesma geração: a repetição idempotente do mesmo evento não altera nada
                // e outro device_id na mesma geração é rejeitado.
                return
            }
            if (sessionBlocked && eventGeneration <= rejectedEventGeneration) return
            generation++
            pending = null
            sessionBlocked = false
            activeDeviceId = deviceId
            activeEventGeneration = eventGeneration
            rejectedEventGeneration = maxOf(rejectedEventGeneration, eventGeneration)
            _uiState.value = ChatUiState()
        }
    }

    companion object {
        const val EMPTY_MESSAGE = "Digite uma mensagem."

        fun factory(
            api: ElionChatApi,
            deviceIdStorage: DeviceIdStorage,
            ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
        ): ViewModelProvider.Factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                require(modelClass.isAssignableFrom(ChatViewModel::class.java)) {
                    "ViewModel desconhecido"
                }
                return ChatViewModel(api, deviceIdStorage, ioDispatcher) as T
            }
        }
    }
}
