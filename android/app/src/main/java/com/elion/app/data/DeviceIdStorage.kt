package com.elion.app.data

enum class InvalidationPersistenceResult {
    PERSISTED,
    SUPERSEDED,
    FAILED,
}

interface DeviceIdStorage {
    fun load(): String?
    fun save(deviceId: String): Boolean
    fun clear(): Boolean
    fun beginInvalidation(expectedDeviceId: String?): Long?
    fun persistInvalidation(token: Long): InvalidationPersistenceResult
}
