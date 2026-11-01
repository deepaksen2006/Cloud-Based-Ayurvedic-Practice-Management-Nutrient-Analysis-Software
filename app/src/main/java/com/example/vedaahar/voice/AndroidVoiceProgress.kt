package com.example.vedaahar.voice

import android.content.Context
import com.example.vedaahar.assessment.AssessmentDraftStore
import com.example.vedaahar.network.PatientSession
import com.example.vedaahar.prakriti.PrakritiResultStore
import com.example.vedaahar.prakriti.generatePrakritiResult
import com.example.vedaahar.vikriti.VikritiResultStore
import com.example.vedaahar.vikriti.generateVikritiResult
import com.example.vedaahar.agni.AgniResultStore
import com.example.vedaahar.agni.generateAgniResult

class AndroidVoiceProgress(private val context: Context, private val owner: String?) : VoiceProgressStore {
    private fun signedIn() = owner != null && PatientSession.currentKey(context) == owner
    override fun read(): VoiceProgress {
        if (!signedIn()) return VoiceProgress()
        val completed = buildSet {
            if (PrakritiResultStore.current(context, owner) != null) add("prakriti")
            if (VikritiResultStore.current(context, owner) != null) add("vikriti")
            if (AgniResultStore.current(context, owner) != null) add("agni")
        }
        val answers = buildMap {
            for (component in listOf("prakriti", "vikriti", "agni")) {
                for ((id, value) in AssessmentDraftStore.answers(context, component, owner)) {
                    val q = NativeVoiceQuestions.all.firstOrNull { it.component == component && it.id == id }
                    if (q != null && q.options.any { it.id == value }) put(q.key, value)
                }
            }
        }
        return VoiceProgress(answers, completed)
    }
    override fun accept(question: VoiceQuestion, optionId: String): VoiceProgress {
        check(signedIn())
        require(question in NativeVoiceQuestions.all && question.options.any { it.id == optionId })
        val before = read()
        require(question.component !in before.completed)
        val native = NativeVoiceQuestions.all.filter { it.component == question.component }
        val answers = native.mapNotNull { q -> before.answers[q.key]?.let { q.id to it } }.toMap() + (question.id to optionId)
        // Fail before advancing the editable draft if durable retention fails.
        if (answers.size == native.size) VoiceAnswerReceiptStore.record(context, question.component, answers, owner)
        AssessmentDraftStore.save(context, question.component, answers, owner)
        check(signedIn())
        if (answers.size == native.size) {
            // The result stores clear editable drafts. Retain exact confirmed
            // choices first, without changing their scorers or result payloads.
            when (question.component) {
                "prakriti" -> PrakritiResultStore.save(context, generatePrakritiResult(answers.mapKeys { it.key.toInt() }), owner)
                "vikriti" -> VikritiResultStore.save(context, generateVikritiResult(answers, PrakritiResultStore.current(context, owner)?.prakritiType ?: "Not assessed"), owner)
                "agni" -> AgniResultStore.save(context, generateAgniResult(answers.mapKeys { it.key.toInt() }), owner)
            }
        }
        return read()
    }
}
