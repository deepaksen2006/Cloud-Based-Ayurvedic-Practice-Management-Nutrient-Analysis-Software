package com.example.vedaahar.voice

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.AuthRequest
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.util.UUID

/** Real gateway, cached TTS and MediaPlayer completion under a separate test UID. */
@RunWith(AndroidJUnit4::class)
class VoiceRuntimePlaybackTest {
    @Test fun fullHindiQuestionAndOptionsAndEnglishWavPlayToCompletion() = runBlocking {
        val app = InstrumentationRegistry.getInstrumentation().targetContext
        check(app.packageName == "com.vedamrit.stabilizationtest")
        val baseUrl = InstrumentationRegistry.getArguments().getString("runtimeApiBaseUrl")
            ?: BuildConfig.AGENTIC_API_BASE_URL
        val id = UUID.randomUUID().toString()
        val registration = ApiClient.createAuthApi(baseUrl).register(AuthRequest(
            "voice-runtime-$id@example.invalid", "Synthetic-only-${UUID.randomUUID()}"))
        assertEquals(201, registration.code())
        val pair = requireNotNull(registration.body())
        val tokens = object : TokenStorage {
            var access: String? = pair.access
            var refresh: String? = pair.refresh
            override fun getAccessToken() = access
            override fun getRefreshToken() = refresh
            override fun hasTokens() = access != null && refresh != null
            override fun saveTokens(accessToken: String, refreshToken: String?) {
                access = accessToken; if (refreshToken != null) refresh = refreshToken
            }
            override fun clear() { access = null; refresh = null }
        }
        val owner = PatientSession.keyFor(pair.access, baseUrl)!!
        val api = ApiClient.createAuthenticatedApi(baseUrl, tokens, VoiceGatewayApi::class.java, owner)
        val gateway = VoiceGatewayRepository(api, owner) { owner }
        val presentation = gateway.hindiPresentation()
        assertEquals(53, presentation.questions.size)
        val question = NativeVoiceQuestions.all.first()
        val translated = requireNotNull(presentation.questions[question.key])
        assertEquals(question.options.map { it.id }, translated.options.map { it.id })
        assertTrue((listOf(translated.prompt) + translated.options.map { it.label }).all { text ->
            text.any { it in '\u0900'..'\u097f' }
        })
        val player = AndroidVoicePlayer()
        try {
            for (locale in listOf("hi", "en")) {
                val raw = gateway.questionAudio(question, locale, id)
                val metadata = VoiceWav.metadata(raw)
                assertTrue(metadata.duration > 1)
                if (locale == "hi") assertEquals(16000, metadata.rate)
                withTimeout(120000) { player.play(raw) }
                println("VOICE_RUNTIME_PLAYBACK locale=$locale completed=true duration=${metadata.duration}")
            }
        } finally { player.stop(); tokens.clear() }
    }
}
