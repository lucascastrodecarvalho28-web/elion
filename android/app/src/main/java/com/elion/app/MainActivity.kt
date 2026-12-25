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
import com.elion.app.ui.pairing.PairingViewModel

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val deviceIdStore = DeviceIdStore(this)
        val deviceIdStorage = object : DeviceIdStorage {
            override fun load(): String? = deviceIdStore.load()
            override fun save(deviceId: String) = deviceIdStore.save(deviceId)
            override fun clear() = deviceIdStore.clear()
        }
        val pairingApi = ElionHttpClient(signer = AndroidKeyStoreSigner())
        setContent {
            val pairingViewModel: PairingViewModel = viewModel(
                factory = PairingViewModel.factory(pairingApi, deviceIdStorage),
            )
            ElionApp(pairingViewModel = pairingViewModel)
        }
    }
}
