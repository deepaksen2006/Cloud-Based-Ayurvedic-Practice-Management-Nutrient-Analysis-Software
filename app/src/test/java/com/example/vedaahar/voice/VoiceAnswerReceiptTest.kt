package com.example.vedaahar.voice

import org.junit.Assert.*
import org.junit.Test

class VoiceAnswerReceiptTest {
    @Test fun receiptIdentityIsStableForSameChoicesAndChangesForDifferentChoices() {
        val answers=NativeVoiceQuestions.all.filter { it.component=="prakriti" }.associate { it.id to "A" }
        val first=VoiceAnswerReceiptStore.receiptId("prakriti",answers)
        assertEquals(64,first.length)
        assertEquals(first,VoiceAnswerReceiptStore.receiptId("prakriti",answers.entries.reversed().associate { it.toPair() }))
        assertNotEquals(first,VoiceAnswerReceiptStore.receiptId("prakriti",answers+("1" to "B")))
    }
    @Test fun allComponentsRequireCompleteCanonicalMapsWithoutAddingScoring() {
        val ids=listOf("prakriti","vikriti","agni").map { component ->
            val answers=NativeVoiceQuestions.all.filter { it.component==component }.associate { it.id to it.options.first().id }
            VoiceAnswerReceiptStore.receiptId(component,answers)
        }
        assertEquals(3,ids.distinct().size)
    }
    @Test fun incompleteUnknownAndInvalidOptionsCannotProduceReceipts() {
        val answers=NativeVoiceQuestions.all.filter { it.component=="agni" }.associate { it.id to it.options.first().id }
        for ((component,bad) in listOf("agni" to (answers-"1"),"agni" to (answers+("8" to "tikshnagni")),"other" to answers)) {
            try { VoiceAnswerReceiptStore.receiptId(component,bad);fail("Reject incomplete/noncanonical receipt") }
            catch (_:IllegalArgumentException) { }
        }
    }
}
