package com.elion.app.data

import android.content.Context
import android.content.SharedPreferences
import com.elion.app.protocol.ElionProtocol

/**
 * Guarda somente o device_id pareado e a marca local de invalidação.
 * A chave privada fica no AndroidKeyStore; código, nonce e assinatura nunca
 * são persistidos.
 *
 * clear(), persistInvalidation() e save() usam commit() síncrono sob [ioLock] e
 * devem rodar fora da thread principal. [load] e [beginInvalidation] usam apenas
 * [stateLock] (somente memória), evitando bloquear a thread principal em disco.
 *
 * Se um commit falhar, o estado em memória não é confiado: enquanto a incerteza
 * existir, load() devolve null. Só um save() bem-sucedido e não superado limpa
 * a incerteza; clear()/persistInvalidation() nunca a removem, mesmo quando o
 * commit dá certo. A marca de invalidação sempre é tentada quando uma escrita falha.
 *
 * Limitações residuais: em encerramento abrupto do processo antes da confirmação
 * do commit em disco ou em falha total de escrita no armazenamento, o estado
 * anterior pode permanecer em disco após reinício, sem garantia de novo 401 do
 * servidor (salvo quando o aparelho foi revogado no servidor).
 */
class DeviceIdStore(private val preferences: SharedPreferences) : DeviceIdStorage {
    constructor(context: Context) : this(
        context.applicationContext.getSharedPreferences(FILE_NAME, Context.MODE_PRIVATE),
    )

    private val stateLock = Any()
    private val ioLock = Any()
    private var uncertain = false
    private var invalidatedInMemory = false
    private var version = 0L
    private var inFlightSaveDeviceId: String? = null

    override fun load(): String? {
        val startVersion = synchronized(stateLock) {
            if (uncertain || invalidatedInMemory) return null
            version
        }
        val deviceId = readStoredDeviceIdSafely()
        return synchronized(stateLock) {
            if (uncertain || invalidatedInMemory || version != startVersion) {
                null
            } else {
                deviceId
            }
        }
    }

    override fun beginInvalidation(expectedDeviceId: String?): Long? = synchronized(stateLock) {
        if (expectedDeviceId != null) {
            val savingDeviceId = inFlightSaveDeviceId
            if (savingDeviceId != null && savingDeviceId != expectedDeviceId) {
                return null
            }
            if (!uncertain && !invalidatedInMemory) {
                val currentDeviceId = readStoredDeviceIdSafely()
                if (currentDeviceId != null && currentDeviceId != expectedDeviceId) {
                    return null
                }
            }
        }
        invalidatedInMemory = true
        ++version
    }

    override fun persistInvalidation(token: Long): InvalidationPersistenceResult = synchronized(ioLock) {
        synchronized(stateLock) {
            if (token != version) return InvalidationPersistenceResult.SUPERSEDED
        }
        val committed = commitSafely {
            preferences.edit()
                .remove(KEY_DEVICE_ID)
                .putBoolean(KEY_INVALIDATED, true)
        }
        if (committed) return InvalidationPersistenceResult.PERSISTED
        synchronized(stateLock) {
            uncertain = true
            invalidatedInMemory = true
        }
        if (persistInvalidationMarkerLocked()) {
            InvalidationPersistenceResult.PERSISTED
        } else {
            InvalidationPersistenceResult.FAILED
        }
    }

    override fun save(deviceId: String): Boolean {
        require(ElionProtocol.isValidDeviceId(deviceId)) { "device_id inválido" }
        return synchronized(ioLock) {
            val saveVersion = synchronized(stateLock) {
                inFlightSaveDeviceId = deviceId
                invalidatedInMemory = true
                ++version
            }
            var completed = false
            try {
                val committed = commitSafely {
                    preferences.edit()
                        .putString(KEY_DEVICE_ID, deviceId)
                        .remove(KEY_INVALIDATED)
                }
                val saved = synchronized(stateLock) {
                    inFlightSaveDeviceId = null
                    completed = true
                    if (committed) {
                        if (version == saveVersion) {
                            uncertain = false
                            invalidatedInMemory = false
                            true
                        } else {
                            false
                        }
                    } else {
                        uncertain = true
                        invalidatedInMemory = true
                        false
                    }
                }
                if (!committed) {
                    persistInvalidationMarkerLocked()
                }
                saved
            } finally {
                if (!completed) {
                    synchronized(stateLock) {
                        inFlightSaveDeviceId = null
                        uncertain = true
                        invalidatedInMemory = true
                    }
                }
            }
        }
    }

    /**
     * Devolve true somente se a invalidação ficou duravelmente registrada no disco
     * (primeiro commit ou fallback da marca). Devolve false se foi superada ou se
     * nem a marca pôde ser gravada.
     */
    override fun clear(): Boolean {
        val token = beginInvalidation(expectedDeviceId = null) ?: return false
        return persistInvalidation(token) == InvalidationPersistenceResult.PERSISTED
    }

    private fun readStoredDeviceIdSafely(): String? = try {
        if (preferences.getBoolean(KEY_INVALIDATED, false)) {
            null
        } else {
            preferences.getString(KEY_DEVICE_ID, null)?.takeIf { ElionProtocol.isValidDeviceId(it) }
        }
    } catch (_: Exception) {
        null
    }

    private fun persistInvalidationMarkerLocked(): Boolean = commitSafely {
        preferences.edit().putBoolean(KEY_INVALIDATED, true)
    }

    private fun commitSafely(build: () -> SharedPreferences.Editor): Boolean = try {
        build().commit()
    } catch (_: Exception) {
        false
    }

    companion object {
        private const val FILE_NAME = "elion_device"
        private const val KEY_DEVICE_ID = "device_id"
        private const val KEY_INVALIDATED = "session_invalidated"

        private val sharedLock = Any()
        @Volatile
        private var sharedInstance: DeviceIdStore? = null

        fun shared(context: Context): DeviceIdStore {
            val existing = sharedInstance
            if (existing != null) return existing
            return synchronized(sharedLock) {
                sharedInstance ?: DeviceIdStore(context.applicationContext).also {
                    sharedInstance = it
                }
            }
        }
    }
}
