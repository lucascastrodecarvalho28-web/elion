package com.elion.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.viewmodel.compose.viewModel
import com.elion.app.data.DeviceIdStorage
import com.elion.app.data.DeviceIdStore
import com.elion.app.network.ElionHttpClient
import com.elion.app.security.AndroidKeyStoreSigner
import com.elion.app.ui.ElionApp
import com.elion.app.ui.chat.ChatViewModel
import com.elion.app.ui.pairing.PairingViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val deviceIdStorage: DeviceIdStorage = DeviceIdStore.shared(this)
        val client = ElionHttpClient(signer = AndroidKeyStoreSigner())
        setContent {
            val pairingViewModel: PairingViewModel = viewModel(
                factory = PairingViewModel.factory(client, deviceIdStorage),
            )
            val chatViewModel: ChatViewModel = viewModel(
                factory = ChatViewModel.factory(client, deviceIdStorage),
            )
            ElionApp(
                pairingViewModel = pairingViewModel,
                chatViewModel = chatViewModel,
            )
        }
    }
}
