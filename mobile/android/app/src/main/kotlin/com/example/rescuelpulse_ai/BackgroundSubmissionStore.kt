package com.example.rescuelpulse_ai

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal object BackgroundSubmissionStore {
    private const val KEY_ALIAS = "rescuelpulse_background_submission"
    private const val KEY_TOKEN = "background_submission_token"
    private const val KEY_ENDPOINT = "background_submission_endpoint"
    private const val TRANSFORMATION = "AES/GCM/NoPadding"

    fun save(context: Context, token: String, endpoint: String) {
        require(token.isNotBlank())
        require(endpoint.startsWith("https://", ignoreCase = true))
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, secretKey())
        val encrypted = cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        val payload = cipher.iv + encrypted
        val saved = preferences(context).edit()
            .putString(KEY_TOKEN, Base64.encodeToString(payload, Base64.NO_WRAP))
            .putString(KEY_ENDPOINT, endpoint)
            .commit()
        check(saved) { "Could not persist background submission configuration." }
    }

    fun read(context: Context): Pair<String, String>? {
        val preferences = preferences(context)
        val endpoint = preferences.getString(KEY_ENDPOINT, null) ?: return null
        val encoded = preferences.getString(KEY_TOKEN, null) ?: return null
        if (!endpoint.startsWith("https://", ignoreCase = true)) return null
        val payload = Base64.decode(encoded, Base64.NO_WRAP)
        val ivLength = 12
        if (payload.size <= ivLength) return null
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(
            Cipher.DECRYPT_MODE,
            secretKey(),
            GCMParameterSpec(128, payload.copyOfRange(0, ivLength))
        )
        val token = cipher.doFinal(payload.copyOfRange(ivLength, payload.size))
            .toString(Charsets.UTF_8)
        return token to endpoint
    }

    fun clear(context: Context) {
        val saved = preferences(context).edit()
            .remove(KEY_TOKEN)
            .remove(KEY_ENDPOINT)
            .commit()
        check(saved) { "Could not clear background submission configuration." }
    }

    private fun preferences(context: Context) =
        context.getSharedPreferences(
            MotionMonitoringService.PREFERENCES,
            Context.MODE_PRIVATE
        )

    private fun secretKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            "AndroidKeyStore"
        )
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }
}
