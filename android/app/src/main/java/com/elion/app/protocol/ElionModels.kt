package com.elion.app.protocol

data class AuthChallenge(
    val deviceId: String,
    val nonceHex: String,
    val expiresInSeconds: Int,
)

data class PairingSuccess(val deviceId: String)

data class ChatReply(val text: String)

enum class ElionErrorKind {
    INVALID_RESPONSE,
    INVALID_REQUEST,
    UNAUTHORIZED,
    CONFLICT,
    RATE_LIMITED,
    PROVIDER_UNAVAILABLE,
    SERVICE_UNAVAILABLE,
    PAYLOAD_TOO_LARGE,
    SERVER_ERROR,
}

fun genericMessage(kind: ElionErrorKind): String = when (kind) {
    ElionErrorKind.INVALID_RESPONSE -> "Resposta inválida do servidor."
    ElionErrorKind.INVALID_REQUEST -> "Requisição inválida."
    ElionErrorKind.UNAUTHORIZED -> "Autenticação recusada. Pareie o aparelho novamente."
    ElionErrorKind.CONFLICT -> "Requisição em conflito. Tente novamente com outra mensagem."
    ElionErrorKind.RATE_LIMITED -> "Limite de tentativas atingido. Aguarde um pouco."
    ElionErrorKind.PROVIDER_UNAVAILABLE -> "Não foi possível obter resposta do servidor."
    ElionErrorKind.SERVICE_UNAVAILABLE -> "Serviço indisponível."
    ElionErrorKind.PAYLOAD_TOO_LARGE -> "Mensagem muito grande."
    ElionErrorKind.SERVER_ERROR -> "Erro inesperado do servidor."
}

sealed interface ElionOutcome<out T> {
    data class Success<T>(val value: T) : ElionOutcome<T>
    data class Failure(val kind: ElionErrorKind, val message: String) : ElionOutcome<Nothing>
}

fun elionFailure(kind: ElionErrorKind): ElionOutcome.Failure =
    ElionOutcome.Failure(kind, genericMessage(kind))
