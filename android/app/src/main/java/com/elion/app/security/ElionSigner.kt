package com.elion.app.security

/**
 * Assinador do aparelho. A implementação Android usa AndroidKeyStore; os testes usam um assinador falso.
 */
interface ElionSigner {
    /** Ponto público não comprimido 04||X||Y em hexadecimal minúsculo (130 caracteres). */
    fun publicKeyUncompressedHex(): String

    /** Assinatura ECDSA P-256 com SHA-256 em DER dos bytes exatos da mensagem. */
    fun signDer(message: ByteArray): ByteArray
}
