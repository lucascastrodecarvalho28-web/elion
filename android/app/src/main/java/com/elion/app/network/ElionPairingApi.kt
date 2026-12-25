package com.elion.app.network

import com.elion.app.protocol.AuthChallenge
import com.elion.app.protocol.ElionOutcome
import com.elion.app.protocol.PairingSuccess

interface ElionPairingApi {
    fun requestChallengeForPair(): ElionOutcome<AuthChallenge>
    fun pair(code: String, challenge: AuthChallenge): ElionOutcome<PairingSuccess>
}
