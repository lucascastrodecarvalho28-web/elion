package com.elion.app.data

import android.content.Context
import android.content.SharedPreferences
import com.elion.app.protocol.ElionProtocol

/**
 * Guarda somente o device_id pareado e a marca local de invalidação.
 * A chave privada fica no AndroidKeyStore; código, nonce e assinatura nunca
 * são persistidos.
 *
 * clear() e save() usam commit() síncrono e devem rodar fora da thread
 * principal. Se um commit falhar, o estado em memória não é confiado:
 * enquanto a incerteza existir, load() devolve null. Só um save() bem-sucedido
 * limpa a incerteza; clear() nunca a remove, mesmo quando o commit dá certo.
 * A marca de invalidação sempre é tentada quando uma escrita falha.
 */
class DeviceIdStore(private val preferences: SharedPreferences) {
    constructor(context: Context) : this(
        context.applicationContext.getSharedPreferences(FILE_NAME, Context.MODE_PRIVATE),
    )

    private val lock = Any()
    private var uncertain = false

    fun load(): String? = synchronized(lock) {
        if (uncertain) return null
        try {
            if (preferences.getBoolean(KEY_INVALIDATED, false)) return null
            preferences.getString(KEY_DEVICE_ID, null)?.takeIf { ElionProtocol.isValidDeviceId(it) }
        } catch (_: Exception) {
            null
        }
    }

    fun save(deviceId: String): Boolean {
        require(ElionProtocol.isValidDeviceId(deviceId)) { "device_id inválido" }
        synchronized(lock) {
            val committed = commitSafely {
                preferences.edit()
                    .putString(KEY_DEVICE_ID, deviceId)
                    .remove(KEY_INVALIDATED)
            }
            if (committed) {
                uncertain = false
                return true
            }
            uncertain = true
            persistInvalidationMarkerLocked()
            return false
        }
    }

    /**
     * Devolve true se a invalidação ficou registrada no disco (primeiro commit
     * ou fallback da marca). Devolve false se nem a marca pôde ser gravada.
     */
    fun clear(): Boolean = synchronized(lock) {
        val committed = commitSafely {
            preferences.edit()
                .remove(KEY_DEVICE_ID)
                .putBoolean(KEY_INVALIDATED, true)
        }
        if (committed) return true
        uncertain = true
        persistInvalidationMarkerLocked()
    }

    private fun persistInvalidationMarkerLocked(): Boolean = commitSafely {
        preferences.edit().putBoolean(KEY_INVALIDATED, true)
    }

    private fun commitSafely(build: () -> SharedPreferences.Editor): Boolean = try {
        build().commit()
    } catch (_: Exception) {
        false
    }

    private companion object {
        const val FILE_NAME = "elion_device"
        const val KEY_DEVICE_ID = "device_id"
        const val KEY_INVALIDATED = "session_invalidated"
    }
}
