package com.elion.app.data

import android.content.Context
import android.content.SharedPreferences
import com.elion.app.protocol.ElionProtocol

/**
 * Guarda somente o device_id pareado. Chave privada fica no AndroidKeyStore;
 * código, nonce e assinatura nunca são persistidos.
 */
class DeviceIdStore(private val preferences: SharedPreferences) {
    constructor(context: Context) : this(
        context.applicationContext.getSharedPreferences(FILE_NAME, Context.MODE_PRIVATE)
    )

    fun load(): String? =
        preferences.getString(KEY_DEVICE_ID, null)?.takeIf { ElionProtocol.isValidDeviceId(it) }

    fun save(deviceId: String) {
        require(ElionProtocol.isValidDeviceId(deviceId)) { "device_id inválido" }
        preferences.edit().putString(KEY_DEVICE_ID, deviceId).apply()
    }

    fun clear() {
        preferences.edit().remove(KEY_DEVICE_ID).apply()
    }

    private companion object {
        const val FILE_NAME = "elion_device"
        const val KEY_DEVICE_ID = "device_id"
    }
}
