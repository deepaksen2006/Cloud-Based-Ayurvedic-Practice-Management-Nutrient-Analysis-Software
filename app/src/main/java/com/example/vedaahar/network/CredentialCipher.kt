package com.example.vedaahar.network

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import okio.ByteString.Companion.toByteString
import okio.ByteString.Companion.decodeBase64
import java.security.KeyStore
import java.security.GeneralSecurityException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

interface CredentialKeys {
    fun key(create: Boolean): SecretKey
    fun reset()
}

class AndroidCredentialKeys(private val alias: String): CredentialKeys {
    override fun key(create: Boolean): SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing=store.getKey(alias,null) as? SecretKey
        if(existing!=null) return existing
        if(!create) throw GeneralSecurityException("Credential key is unavailable")
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true).build())
        }.generateKey()
    }
    override fun reset() {KeyStore.getInstance("AndroidKeyStore").apply {load(null)}.deleteEntry(alias)}
}

/** Platform AES-256-GCM; provider generates the IV and verifies the 128-bit tag. */
class CredentialCipher(private val keys: CredentialKeys) {
    fun seal(plaintext: String, aad: String): String {
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,keys.key(true));cipher.updateAAD(aad.toByteArray(Charsets.UTF_8))
        val encrypted=cipher.doFinal(plaintext.toByteArray(Charsets.UTF_8))
        check(cipher.iv.size==12)
        return "1:${cipher.iv.toByteString().base64()}:${encrypted.toByteString().base64()}"
    }
    fun open(box: String, aad: String): String {
        require(box.length<=850_000)
        val parts=box.split(':');require(parts.size==3&&parts[0]=="1")
        val iv=parts[1].decodeBase64()?.toByteArray() ?: throw GeneralSecurityException("Invalid credential envelope")
        val data=parts[2].decodeBase64()?.toByteArray() ?: throw GeneralSecurityException("Invalid credential envelope")
        require(iv.size==12&&data.size>=16&&data.size<=600_000)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,keys.key(false),GCMParameterSpec(128,iv));cipher.updateAAD(aad.toByteArray(Charsets.UTF_8))
        return cipher.doFinal(data).toString(Charsets.UTF_8)
    }
    fun reset()=keys.reset()
}
