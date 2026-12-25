package com.elion.app.network

import com.elion.app.protocol.ChatReply
import com.elion.app.protocol.ElionOutcome

interface ElionChatApi {
    fun chat(deviceId: String, requestId: String, message: String): ElionOutcome<ChatReply>
}
