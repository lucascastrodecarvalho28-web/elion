package com.elion.app.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import com.elion.app.ui.chat.ChatScreen
import com.elion.app.ui.chat.ChatViewModel
import com.elion.app.ui.pairing.PairingScreen
import com.elion.app.ui.pairing.PairingViewModel
import com.elion.app.ui.theme.ElionTheme

@Composable
fun ElionApp(
    pairingViewModel: PairingViewModel,
    chatViewModel: ChatViewModel,
    modifier: Modifier = Modifier,
) {
    val pairingState by pairingViewModel.uiState.collectAsState()
    val chatState by chatViewModel.uiState.collectAsState()

    LaunchedEffect(chatState.unauthenticated, chatState.invalidationPending) {
        if (chatState.unauthenticated && !chatState.invalidationPending) {
            pairingViewModel.onSessionCleared()
            chatViewModel.resetSession()
        }
    }

    LaunchedEffect(pairingState.pairedDeviceId, pairingState.pairingGeneration) {
        val deviceId = pairingState.pairedDeviceId
        if (deviceId != null) {
            chatViewModel.onSessionPaired(deviceId, pairingState.pairingGeneration)
        }
    }

    ElionTheme {
        Surface(modifier = modifier.fillMaxSize()) {
            if (pairingState.isPaired) {
                ChatScreen(
                    state = chatState,
                    onInputChanged = chatViewModel::onInputChanged,
                    onSend = chatViewModel::send,
                    onResend = chatViewModel::resend,
                )
            } else {
                PairingScreen(
                    state = pairingState,
                    onCodeChanged = pairingViewModel::onCodeChanged,
                    onSubmit = pairingViewModel::submitPairing,
                )
            }
        }
    }
}
