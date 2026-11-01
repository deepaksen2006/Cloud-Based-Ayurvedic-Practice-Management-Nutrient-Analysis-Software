package com.example.vedaahar.voice

import com.example.vedaahar.network.*
import com.google.gson.Gson
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.*
import okio.Buffer
import org.junit.*
import org.junit.Assert.*
import java.util.Base64
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.io.File

class VoiceGatewayHttpTest {
    private val server = MockWebServer()
    private val gson = Gson()
    private val bank = "a".repeat(64)
    private val assessment = "11111111-1111-4111-8111-111111111111"
    private val contextId = "22222222-2222-4222-8222-222222222222"
    private val wav = VoiceWav.encode(ShortArray(16000) { 300 })
    private lateinit var base: String
    private lateinit var owner: String
    private lateinit var tokens: Tokens
    private var question = NativeVoiceQuestions.all.first()
    private var locale = "en"
    private var refreshOnce = false
    private var transcriptions = 0
    private var changePatient = false
    private var badManifest = false
    private var mutate: (VoiceInterpretDto) -> VoiceInterpretDto = { it }
    private var status = "matched"
    private var badAudioHash = false
    private var catalog: VoiceHindiCatalogDto? = null
    private var badTranslationHeader = false
    private var badTranslationContext = false
    @Before fun start() {
        server.start(); base = server.url("/").toString()
        tokens = Tokens(jwt(1, "old")); owner = PatientSession.keyFor(tokens.access, base)!!
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val id = request.getHeader("X-Request-ID").orEmpty()
                fun json(value: Any, code: Int = 200) = MockResponse().setResponseCode(code).setHeader("Content-Type", "application/json").setHeader("X-Request-ID", id).setBody(gson.toJson(value))
                return when (request.path) {
                    "/api/voice/manifest/" -> {
                        val components = listOf("prakriti", "vikriti", "agni").map { component -> VoiceComponentDto(component,
                            NativeVoiceQuestions.all.filter { it.component == component }.map { q ->
                                VoiceQuestionDto(q.id, if (badManifest) q.prompt + "changed" else q.prompt, q.options.map { VoiceOptionDto(it.id, it.label) }) }) }
                        json(VoiceManifestDto(1, bank, "en", components))
                    }
                    "/api/voice/translations/hi/" -> if (catalog == null) json(emptyMap<String,String>(),422) else json(catalog!!)
                    "/api/voice/contexts/" -> {
                        val body = gson.fromJson(request.body.clone().readUtf8(), VoiceContextRequest::class.java)
                        json(VoiceContextDto("synthetic-signed-context", contextId, assessment, bank, locale, 0, 900, body.questionLocale,
                            VoiceQuestionDto(question.id, question.prompt, question.options.map { VoiceOptionDto(it.id, it.label) }, question.component),
                            if (badTranslationContext) "0".repeat(64) else body.translationVersion, catalog?.preview ?: false),201)
                    }
                    "/api/voice/transcribe/" -> {
                        transcriptions++
                        if (changePatient) tokens.access = jwt(2, "other")
                        if (refreshOnce && transcriptions == 1) json(emptyMap<String, String>(), 401)
                        else json(VoiceTranscriptDto(id, contextId, assessment, bank, locale, 0,
                            VoiceQuestionRef(question.component, question.id), "transcribed", "option two", if (locale == "hi") "indicconformer_hi" else "whisper_en", 1.0))
                    }
                    "/api/auth/token/refresh/" -> json(mapOf("access" to jwt(1, "new")))
                    "/api/voice/interpret-answer/" -> {
                        val ids = if (status == "ambiguous") question.options.take(2).map { it.id } else if (status == "no_match") emptyList() else listOf(question.options[1].id)
                        json(mutate(VoiceInterpretDto(id, contextId, assessment, bank, locale, 0, VoiceQuestionRef(question.component, question.id),
                            status, ids, if (status == "matched") ids[0] else null, status == "matched", "deterministic", "explicit_option_command", null)))
                    }
                    "/api/voice/synthesize/" -> MockResponse().setHeader("Content-Type", "audio/wav").setHeader("X-Request-ID", id)
                        .setHeader("X-Voice-Context-ID", contextId).setHeader("X-Voice-Bank-Version", bank).setHeader("X-Audio-Sample-Rate", "16000")
                        .setHeader("X-Audio-SHA256", if (badAudioHash) "bad" else MessageDigest.getInstance("SHA-256").digest(wav).joinToString("") { "%02x".format(it) })
                        .setHeader("X-Voice-Question-Locale", if (locale == "hi") "hi" else "en")
                        .setHeader("X-Voice-Translation-Version", if (badTranslationHeader) "wrong" else catalog?.version.orEmpty())
                        .setBody(Buffer().write(wav))
                    else -> json(emptyMap<String, String>(), 404)
                }
            }
        }
    }
    @After fun stop() { server.shutdown() }
    private fun repository() = VoiceGatewayRepository(ApiClient.createAuthenticatedApi(base, tokens, VoiceGatewayApi::class.java, owner), owner) { PatientSession.keyFor(tokens.access, base) }
    private fun request() = requireNotNull(server.takeRequest(5, TimeUnit.SECONDS))
    @Test fun recordPipelineUsesOnlyDjangoPathsJwtRawWavAndSignedQuestionContext() = runTest {
        val turn = repository().recognize(wav, question, locale, assessment)
        assertEquals("B", turn.candidate)
        val requests = List(4) { request() }
        assertEquals(listOf("/api/voice/manifest/", "/api/voice/contexts/", "/api/voice/transcribe/", "/api/voice/interpret-answer/"), requests.map { it.path })
        requests.forEach { assertEquals("Bearer ${tokens.access}", it.getHeader("Authorization")); assertEquals(server.hostName, it.requestUrl!!.host) }
        assertArrayEquals(wav, requests[2].body.readByteArray())
        for (i in listOf(1, 3)) {
            assertEquals("application/json; charset=UTF-8", requests[i].getHeader("Content-Type"))
        }
        assertEquals("audio/wav", requests[2].getHeader("Content-Type")); assertEquals("synthetic-signed-context", requests[2].getHeader("X-Voice-Context"))
        val body = org.json.JSONObject(requests[3].body.readUtf8())
        assertEquals(setOf("context", "transcript"), body.keys().asSequence().toSet())
        assertTrue(requests.all { it.requestUrl!!.encodedPath.startsWith("/api/voice/") })
    }
    @Test fun hindiInputUsesSameCanonicalQuestionAndNoHindiQuestionSynthesis() = runTest {
        locale = "hi"; val result = repository().recognize(wav, question, locale, assessment)
        assertEquals("B", result.candidate)
        try { repository().questionAudio(question, "hi", assessment); fail("Hindi playback is gated") } catch (_: VoiceFailure) { }
        val paths=List(server.requestCount) { request().path }
        assertFalse(paths.contains("/api/voice/synthesize/"))
        assertTrue(paths.contains("/api/voice/translations/hi/"))
    }
    private fun draft(): VoiceHindiCatalogDto {
        val path = listOf(File("backend/apps/voice_gateway/data/hi.json"),File("../backend/apps/voice_gateway/data/hi.json")).first { it.isFile }
        val raw = org.json.JSONObject(path.readText(Charsets.UTF_8)).put("translation_version","b".repeat(64))
            .put("review_status","pending_human_review").put("approved",false).put("preview",true).put("enabled",true)
            .put("canonical_bank_version",bank)
        return gson.fromJson(raw.toString(),VoiceHindiCatalogDto::class.java)
    }
    @Test fun allHindiMappingsKeepNativeIdsOrderAndMissingFourthAgniOption() = runTest {
        catalog=draft()
        val presentation=repository().hindiPresentation()
        assertTrue(presentation.preview);assertEquals(53,presentation.questions.size)
        NativeVoiceQuestions.all.forEach { q -> assertEquals(q.options.map { it.id },presentation.questions.getValue(q.key).options.map { it.id }) }
        assertEquals(3,presentation.questions.getValue("agni:8").options.size)
    }
    @Test fun reviewedCatalogIsAcceptedWithoutDraftPreview() = runTest {
        locale="hi";catalog=draft().copy(approved=true,preview=false,reviewStatus="human_reviewed")
        val repo=VoiceGatewayRepository(ApiClient.createAuthenticatedApi(base,tokens,VoiceGatewayApi::class.java,owner),owner,false) { owner }
        val presentation=repo.hindiPresentation()
        assertFalse(presentation.preview)
        assertEquals(53,presentation.questions.size)
        assertArrayEquals(wav,repo.questionAudio(question,"hi",assessment))
    }
    @Test fun hindiAudioAndRecognitionBindSameTranslationVersionAndCanonicalIds() = runTest {
        locale="hi";catalog=draft();val repo=repository();repo.hindiPresentation()
        assertArrayEquals(wav,repo.questionAudio(question,"hi",assessment))
        assertEquals("B",repo.recognize(wav,question,"hi",assessment).candidate)
        val requests=List(server.requestCount) { request() }
        requests.filter { it.path=="/api/voice/contexts/" }.forEach {
            val body=org.json.JSONObject(it.body.readUtf8())
            assertEquals("hi",body.getString("question_locale"));assertEquals(catalog!!.version,body.getString("translation_version"))
        }
    }
    @Test fun draftRejectedWhenPreviewDisallowedAndWrongMappingsFailBeforeSynthesis() = runTest {
        catalog=draft()
        val release=VoiceGatewayRepository(ApiClient.createAuthenticatedApi(base,tokens,VoiceGatewayApi::class.java,owner),owner,false) { owner }
        try { release.hindiPresentation();fail("Draft must not reach release") } catch (_:VoiceFailure) { }
        val valid=catalog!!
        for (bad in listOf(valid.copy(bankVersion="0".repeat(64)),valid.copy(components=valid.components.reversed()),
            valid.copy(approved=true),valid.copy(components=valid.components.dropLast(1)))) {
            catalog=bad
            try { repository().hindiPresentation();fail("Bad catalog") } catch (_:VoiceFailure) { }
        }
        assertTrue(List(server.requestCount) { request() }.none { it.path=="/api/voice/synthesize/" })
    }
    @Test fun hindiRejectsChangedAudioAndContextVersion() = runTest {
        locale="hi";catalog=draft();val repo=repository();repo.hindiPresentation()
        badTranslationContext=true
        try { repo.questionAudio(question,"hi",assessment);fail("Changed context version") } catch (_:VoiceFailure) { }
        badTranslationContext=false;badTranslationHeader=true
        try { repo.questionAudio(question,"hi",assessment);fail("Changed audio version") } catch (_:VoiceFailure) { }
    }
    @Test fun manifestMismatchStopsBeforeContextOrAudioUpload() = runTest {
        badManifest = true
        try { repository().recognize(wav, question, locale, assessment); fail("Mismatch") } catch (_: VoiceFailure) { }
        assertEquals(1, server.requestCount)
    }
    @Test fun ambiguousAndNoMatchNeverReturnAnAcceptedChoice() = runTest {
        val repo = repository()
        status = "ambiguous"; assertNull(repo.recognize(wav, question, locale, assessment).candidate)
        status = "no_match"; assertNull(repo.recognize(wav, question, locale, assessment).candidate)
    }
    @Test fun unknownOptionAndLlmSourceAreRejectedEvenWithOtherwiseValidResponse() = runTest {
        question = NativeVoiceQuestions.all.single { it.key == "agni:8" }
        val repo = repository()
        for (change in listOf<(VoiceInterpretDto) -> VoiceInterpretDto>(
            { it.copy(candidateIds = listOf("tikshnagni"), optionId = "tikshnagni") }, { it.copy(source = "ollama") },
            { it.copy(requiresConfirmation = false) }, { it.copy(question = VoiceQuestionRef("agni", "9")) },
            { it.copy(contextId = "wrong") }, { it.copy(candidateIds = listOf("vishamagni", "vishamagni")) })) {
            mutate = change
            try { repo.recognize(wav, question, locale, assessment); fail("Invalid response") } catch (_: VoiceFailure) { }
        }
    }
    @Test fun jwtRefreshReplaysTheIdenticalAudioAndContextWithoutChangingOwner() = runTest {
        refreshOnce = true
        repository().recognize(wav, question, locale, assessment)
        val requests = List(6) { request() }
        val audio = requests.filter { it.path == "/api/voice/transcribe/" }
        assertEquals(2, audio.size); assertArrayEquals(audio[0].body.readByteArray(), audio[1].body.readByteArray())
        assertEquals(audio[0].getHeader("X-Voice-Context"), audio[1].getHeader("X-Voice-Context"))
        assertEquals(audio[0].getHeader("X-Request-ID"), audio[1].getHeader("X-Request-ID"))
        val refresh = requests.single { it.path == "/api/auth/token/refresh/" }
        assertNull(refresh.getHeader("Authorization"))
        assertNotEquals(audio[0].getHeader("Authorization"), audio[1].getHeader("Authorization"))
    }
    @Test fun accountChangeBeforeRequestAndDuringResponseCannotPublishOldPatientTurn() = runTest {
        val repo = repository(); tokens.access = jwt(2, "other")
        try { repo.recognize(wav, question, locale, assessment); fail("Wrong patient") } catch (_: VoiceFailure) { }
        assertEquals(0, server.requestCount)
        tokens.access = jwt(1, "old"); changePatient = true
        try { repo.recognize(wav, question, locale, assessment); fail("Late other session") } catch (_: VoiceFailure) { }
        assertEquals(3, server.requestCount)
    }
    @Test fun englishWavIsVerifiedAndWrongHashRejected() = runTest {
        val repo = repository()
        assertArrayEquals(wav, repo.questionAudio(question, "en", assessment))
        badAudioHash = true
        try { repo.questionAudio(question, "en", assessment); fail("Unverified audio") } catch (_: VoiceFailure) { }
    }
    @Test fun serverErrorsAndOversizeBodiesNeverExposePrivateErrorContent() = runTest {
        server.dispatcher = object : Dispatcher() { override fun dispatch(request: RecordedRequest) = MockResponse().setResponseCode(503)
            .setBody("""{"error":{"code":"voice_unavailable","message":"PRIVATE_INTERNAL_SECRET"}}""") }
        try { repository().recognize(wav, question, locale, assessment); fail("Unavailable") }
        catch (error: VoiceFailure) { assertFalse(error.publicMessage.contains("PRIVATE_INTERNAL_SECRET")) }
        try { VoiceGatewayRepository.readBounded(java.io.ByteArrayInputStream(ByteArray(17)), 16); fail("Oversize") } catch (_: VoiceFailure) { }
    }
    @Test fun redirectsAreNotFollowedWithPatientAudioOrCredentials() = runTest {
        server.dispatcher = object : Dispatcher() { override fun dispatch(request: RecordedRequest) = MockResponse().setResponseCode(307).setHeader("Location", server.url("/api/v1/transcribe")) }
        try { repository().recognize(wav, question, locale, assessment); fail("Redirect") } catch (_: VoiceFailure) { }
        assertEquals(1, server.requestCount)
    }
    private fun jwt(id: Int, suffix: String) = "header.${Base64.getUrlEncoder().withoutPadding().encodeToString("{\"user_id\":$id}".toByteArray())}.$suffix"
    private class Tokens(var access: String) : TokenStorage {
        private var refresh = "synthetic-refresh"
        override fun getAccessToken() = access
        override fun getRefreshToken() = refresh
        override fun hasTokens() = access.isNotBlank()
        override fun saveTokens(accessToken: String, refreshToken: String?) { access = accessToken; if (refreshToken != null) refresh = refreshToken }
        override fun clear() { access = ""; refresh = "" }
    }
}
