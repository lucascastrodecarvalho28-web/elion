package com.elion.app.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import com.elion.app.ui.chat.ChatScreen
import com.elion.app.ui.pairing.PairingScreen
import com.elion.app.ui.pairing.PairingViewModel
import com.elion.app.ui.theme.ElionTheme

@Composable
fun ElionApp(
    pairingViewModel: PairingViewModel,
    modifier: Modifier = Modifier,
) {
    val state by pairingViewModel.uiState.collectAsState()

    ElionTheme {
        Surface(modifier = modifier.fillMaxSize()) {
            if (state.isPaired) {
                ChatScreen()
            } else {
                PairingScreen(
                    state = state,
                    onCodeChanged = pairingViewModel::onCodeChanged,
                    onSubmit = pairingViewModel::submitPairing,
                )
            }
        }
    }
}
