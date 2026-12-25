package com.elion.app.data

interface DeviceIdStorage {
    fun load(): String?
    fun save(deviceId: String): Boolean
    fun clear(): Boolean
}
