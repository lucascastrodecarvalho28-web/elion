package com.elion.app.ui.pairing

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.elion.app.data.DeviceIdStorage
import com.elion.app.network.ElionPairingApi
import com.elion.app.protocol.ElionErrorKind
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.ElionProtocol
import com.elion.app.protocol.genericMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale

data class PairingUiState(
    val code: String = "",
    val isLoading: Boolean = false,
    val errorMessage: String? = null,
    val pairedDeviceId: String? = null,
    val pairingGeneration: Long = 0,
) {
    val isPaired: Boolean get() = pairedDeviceId != null
}

class PairingViewModel(
    private val api: ElionPairingApi,
    private val deviceIdStorage: DeviceIdStorage,
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
) : ViewModel() {

    private val _uiState = MutableStateFlow(
        PairingUiState(pairedDeviceId = loadDeviceIdSafely()),
    )
    val uiState: StateFlow<PairingUiState> = _uiState.asStateFlow()

    private fun loadDeviceIdSafely(): String? = try {
        deviceIdStorage.load()?.takeIf { ElionProtocol.isValidDeviceId(it) }
    } catch (_: Exception) {
        // Falha de leitura não derruba o app nem vaza detalhe: abre no pareamento.
        null
    }

    /** Volta ao pareamento em memória após uma sessão invalidada (por exemplo, 401). */
    fun onSessionCleared() {
        val current = _uiState.value
        _uiState.value = PairingUiState(pairingGeneration = current.pairingGeneration + 1)
    }

    fun onCodeChanged(value: String) {
        _uiState.update { current ->
            if (current.isLoading || current.isPaired) {
                current
            } else {
                current.copy(code = value, errorMessage = null)
            }
        }
    }

    fun submitPairing() {
        val normalizedCode: String
        while (true) {
            val current = _uiState.value
            if (current.isLoading || current.isPaired) return

            val candidate = normalizeCode(current.code)
            if (!pairingCodePattern.matches(candidate)) {
                if (_uiState.compareAndSet(
                        current,
                        current.copy(isLoading = false, errorMessage = INVALID_CODE_MESSAGE),
                    )
                ) {
                    return
                }
                continue
            }

            if (_uiState.compareAndSet(
                    current,
                    current.copy(isLoading = true, errorMessage = null),
                )
            ) {
                normalizedCode = candidate
                break
            }
        }

        viewModelScope.launch {
            try {
                val outcome = withContext(ioDispatcher) {
                    val challengeOutcome = api.requestChallengeForPair()
                    when (challengeOutcome) {
                        is ElionOutcome.Failure -> challengeOutcome
                        is ElionOutcome.Success -> api.pair(normalizedCode, challengeOutcome.value)
                    }
                }
                when (outcome) {
                    is ElionOutcome.Success -> {
                        val deviceId = outcome.value.deviceId
                        if (!ElionProtocol.isValidDeviceId(deviceId)) {
                            _uiState.update {
                                it.copy(
                                    isLoading = false,
                                    errorMessage = genericMessage(ElionErrorKind.INVALID_RESPONSE),
                                )
                            }
                        } else {
                            val saved = try {
                                withContext(ioDispatcher) { deviceIdStorage.save(deviceId) }
                            } catch (cancelled: CancellationException) {
                                throw cancelled
                            } catch (_: Exception) {
                                false
                            }
                            if (saved) {
                                val nextGeneration = _uiState.value.pairingGeneration + 1
                                _uiState.value = PairingUiState(
                                    pairedDeviceId = deviceId,
                                    pairingGeneration = nextGeneration,
                                )
                            } else {
                                // O pareamento existe no servidor, mas não foi salvo localmente.
                                // Não ativa a sessão; o usuário tenta parear novamente.
                                _uiState.update {
                                    it.copy(isLoading = false, errorMessage = SAVE_FAILED_MESSAGE)
                                }
                            }
                        }
                    }
                    is ElionOutcome.Failure -> {
                        _uiState.update {
                            it.copy(
                                isLoading = false,
                                errorMessage = genericMessage(outcome.kind),
                            )
                        }
                    }
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        errorMessage = genericMessage(ElionErrorKind.SERVICE_UNAVAILABLE),
                    )
                }
            }
        }
    }

    companion object {
        const val INVALID_CODE_MESSAGE = "Código inválido. Use o formato XXXX-XXXX-XXXX-XXXX."
        const val SAVE_FAILED_MESSAGE = "Não foi possível salvar o pareamento. Tente novamente."
        private val pairingCodePattern = Regex("^[A-Z2-7]{4}(-[A-Z2-7]{4}){3}$")

        fun normalizeCode(raw: String): String = raw.trim().uppercase(Locale.ROOT)

        fun isValidPairingCode(raw: String): Boolean =
            pairingCodePattern.matches(normalizeCode(raw))

        fun factory(
            api: ElionPairingApi,
            deviceIdStorage: DeviceIdStorage,
            ioDispatcher: CoroutineDispatcher = Dispatchers.IO,
        ): ViewModelProvider.Factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                require(modelClass.isAssignableFrom(PairingViewModel::class.java)) {
                    "ViewModel desconhecido"
                }
                return PairingViewModel(api, deviceIdStorage, ioDispatcher) as T
            }
        }
    }
}
