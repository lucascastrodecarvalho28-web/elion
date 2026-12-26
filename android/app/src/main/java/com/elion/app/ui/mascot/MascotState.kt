package com.elion.app.ui.mascot

import com.elion.app.ui.chat.ChatUiState

/**
 * Estados visuais do mascote derivados exclusivamente do estado real do chat.
 * Não representa atividade cognitiva interna nem usa temporizadores artificiais.
 */
enum class MascotState {
    /** Aguardando ação do usuário, ou estado neutro enquanto a sessão está sendo encerrada. */
    IDLE,

    /** Requisição de envio em andamento na rede. */
    SENDING,

    /** Última mensagem recebida do servidor e campo de entrada vazio. */
    REPLIED,

    /** Erro real de validação local ou de comunicação exposto pelo chat. */
    ERROR,
}

/**
 * Deriva o estado visual do mascote de forma determinística a partir de [ChatUiState].
 *
 * Precedência:
 * 1. `unauthenticated` ou `invalidationPending` prevalecem sobre os demais estados e
 *    retornam [MascotState.IDLE], impedindo animação de envio durante a invalidação.
 * 2. `isLoading` resulta em [MascotState.SENDING].
 * 3. `errorMessage != null` resulta em [MascotState.ERROR].
 * 4. Última mensagem com `fromUser == false` e `input` vazio resulta em [MascotState.REPLIED].
 * 5. Demais casos resultam em [MascotState.IDLE].
 */
fun deriveMascotState(state: ChatUiState): MascotState = when {
    state.unauthenticated || state.invalidationPending -> MascotState.IDLE
    state.isLoading -> MascotState.SENDING
    state.errorMessage != null -> MascotState.ERROR
    state.messages.lastOrNull()?.fromUser == false && state.input.isEmpty() -> MascotState.REPLIED
    else -> MascotState.IDLE
}

/**
 * Política de animação contínua: permitida somente durante [MascotState.SENDING]
 * quando as animações estão habilitadas pelo sistema/preferência.
 */
fun shouldAnimateContinuously(state: MascotState, animationsEnabled: Boolean): Boolean =
    state == MascotState.SENDING && animationsEnabled

/**
 * Sobrecarga de conveniência para avaliar a política diretamente sobre [ChatUiState].
 */
fun shouldAnimateContinuously(chatState: ChatUiState, animationsEnabled: Boolean): Boolean =
    shouldAnimateContinuously(deriveMascotState(chatState), animationsEnabled)
