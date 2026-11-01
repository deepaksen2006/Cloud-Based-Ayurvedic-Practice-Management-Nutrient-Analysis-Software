package com.example.vedaahar.voice

import com.example.vedaahar.prakriti.generatePrakritiResult
import com.example.vedaahar.vikriti.generateVikritiResult
import com.example.vedaahar.agni.generateAgniResult
import com.google.gson.GsonBuilder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test
import java.io.File

/** Simulated recognition, real ViewModel confirmation and native Kotlin engines. */
@OptIn(ExperimentalCoroutinesApi::class)
class Phase8ScoringParityTest {
    private class Progress : VoiceProgressStore {
        var value = VoiceProgress()
        override fun read() = value
        override fun accept(question: VoiceQuestion, optionId: String): VoiceProgress {
            require(question == value.next && question.options.any { it.id == optionId })
            value = value.copy(answers = value.answers + (question.key to optionId))
            return value
        }
    }

    private fun score(answers: Map<String, String>): Map<String, Any> {
        fun component(name: String) = answers.filterKeys { it.startsWith("$name:") }
            .mapKeys { it.key.substringAfter(':') }
        val prakriti = generatePrakritiResult(component("prakriti").mapKeys { it.key.toInt() })
        return linkedMapOf("prakriti" to prakriti,
            "vikriti" to generateVikritiResult(component("vikriti"), prakriti.prakritiType).copy(completedAtMillis = 0),
            "agni" to generateAgniResult(component("agni").mapKeys { it.key.toInt() }).copy(completedAtMillis = 0))
    }

    private fun validate(choice: (VoiceQuestion, Int) -> String): Map<String, Any> = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        Dispatchers.setMain(dispatcher)
        val progress = Progress()
        val expected = NativeVoiceQuestions.all.mapIndexed { index, q -> q.key to choice(q, index) }.toMap()
        val gateway = object : VoiceGateway {
            override fun sessionValid() = true
            override suspend fun recognize(wav: ByteArray, question: VoiceQuestion, locale: String, assessmentId: String) =
                VoiceTurn("synthetic explicit choice", expected.getValue(question.key))
            override suspend fun questionAudio(question: VoiceQuestion, locale: String, assessmentId: String) = error("No playback in model-free test")
        }
        val recorder = object : VoiceRecorder {
            override suspend fun record() = byteArrayOf(1, 2)
            override fun stop() {}
            override fun cancel() {}
        }
        val player = object : VoicePlayer {
            override suspend fun play(wav: ByteArray) = error("No playback in model-free test")
            override fun stop() {}
        }
        val model = VoiceAssessmentViewModel(gateway, recorder, player, progress)
        try {
            NativeVoiceQuestions.all.forEachIndexed { index, question ->
                assertEquals(question, model.state.value.question)
                model.microphone(true)
                advanceUntilIdle()
                assertEquals(index, progress.read().answered)
                assertEquals(expected[question.key], model.state.value.candidate)
                model.confirm()
                assertEquals(index + 1, progress.read().answered)
            }
            assertNull(model.state.value.question)
            assertEquals(53, expected.size)
            assertEquals(expected, progress.read().answers)
            assertEquals(score(expected), score(progress.read().answers))
        } finally { model.leave(); Dispatchers.resetMain() }
        // Optional synthetic evidence for API/device validation; no patient data.
        evidence = mapOf("questions" to 53, "recognition" to "mocked", "explicit_confirmations" to 53,
            "answers" to expected, "canonical" to score(expected), "parity" to true)
    }.let { evidence }

    private var evidence: Map<String, Any> = emptyMap()

    @Test fun allCanonicalOptionsAcrossFourCompleteSimulatedVoiceRunsMatchTextScoring() {
        repeat(4) { offset -> validate { question, index -> question.options[(index + offset) % question.options.size].id } }
    }

    @Test fun dedicatedLiveFixtureUsesNativeScoresAfterFiftyThreeExplicitConfirmations() {
        val result = validate { q, _ -> when (q.component) {
            "prakriti" -> q.options[1].id
            "vikriti" -> q.options.first().id
            else -> q.options.single { it.id == "samagni" }.id
        } }
        System.getenv("PHASE8_EVIDENCE_DIR")?.let { directory ->
            File(directory).apply { mkdirs() }.resolve("kotlin-parity.json")
                .writeText(GsonBuilder().setPrettyPrinting().create().toJson(result))
        }
    }
}
