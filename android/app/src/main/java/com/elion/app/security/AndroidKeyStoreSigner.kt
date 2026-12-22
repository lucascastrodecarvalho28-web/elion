package com.elion.app.security

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import com.elion.app.protocol.ElionProtocol
import java.math.BigInteger
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec

/**
 * Chave ECDSA P-256 no AndroidKeyStore. A privada nunca sai do armazenamento do sistema.
 * Não exige biometria ou autenticação do usuário por assinatura.
 */
class AndroidKeyStoreSigner : ElionSigner {
    override fun publicKeyUncompressedHex(): String {
        val entry = getOrCreateEntry()
        val publicKey = entry.certificate.publicKey as ECPublicKey
        val x = fixed32(publicKey.w.affineX)
        val y = fixed32(publicKey.w.affineY)
        val uncompressed = ByteArray(65)
        uncompressed[0] = 0x04
        System.arraycopy(x, 0, uncompressed, 1, 32)
        System.arraycopy(y, 0, uncompressed, 33, 32)
        return ElionProtocol.hexLower(uncompressed)
    }

    override fun signDer(message: ByteArray): ByteArray {
        val entry = getOrCreateEntry()
        val signer = Signature.getInstance("SHA256withECDSA")
        signer.initSign(entry.privateKey)
        signer.update(message)
        return signer.sign()
    }

    @Synchronized
    private fun getOrCreateEntry(): KeyStore.PrivateKeyEntry {
        val keyStore = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = keyStore.getEntry(ALIAS, null) as? KeyStore.PrivateKeyEntry
        if (existing != null) return existing

        val generator = KeyPairGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_EC,
            KEYSTORE_PROVIDER,
        )
        val spec = KeyGenParameterSpec.Builder(
            ALIAS,
            KeyProperties.PURPOSE_SIGN,
        )
            .setAlgorithmParameterSpec(ECGenParameterSpec(CURVE))
            .setDigestAlgorithms(arrayOf(KeyProperties.DIGEST_SHA256))
            .setUserAuthenticationRequired(false)
            .build()
        generator.initialize(spec)
        generator.generateKeyPair()
        return keyStore.getEntry(ALIAS, null) as KeyStore.PrivateKeyEntry
    }

    private fun fixed32(value: BigInteger): ByteArray {
        val bytes = value.toByteArray()
        if (bytes.size == 32) return bytes
        if (bytes.size > 32) return bytes.copyOfRange(bytes.size - 32, bytes.size)
        val out = ByteArray(32)
        System.arraycopy(bytes, 0, out, 32 - bytes.size, bytes.size)
        return out
    }

    private companion object {
        const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        const val ALIAS = "elion-v1-device-key"
        const val CURVE = "secp256r1"
    }
}
