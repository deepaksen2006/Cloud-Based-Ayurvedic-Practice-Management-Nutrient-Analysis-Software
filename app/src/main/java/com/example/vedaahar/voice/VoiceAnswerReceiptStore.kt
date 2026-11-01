package com.example.vedaahar.voice

import android.content.Context
import com.example.vedaahar.network.PatientSession
import org.json.JSONObject
import java.security.MessageDigest

/** Local confirmed-choice retention, not scoring or proof of microphone input.
 * Completed editable drafts are cleared by existing result stores. Keep their
 * exact IDs/choices privately so a completed component can still be audited.
 */
internal object VoiceAnswerReceiptStore {
    internal fun receiptId(component: String, answers: Map<String, String>): String {
        val native = NativeVoiceQuestions.all.filter { it.component == component }
        require(native.isNotEmpty() && answers.keys == native.map { it.id }.toSet())
        require(native.all { q -> q.options.any { it.id == answers[q.id] } })
        val canonical = component + "\n" + answers.toSortedMap().entries.joinToString("\n") { "${it.key}=${it.value}" }
        return MessageDigest.getInstance("SHA-256").digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }
    }

    @Synchronized fun record(context: Context, component: String, answers: Map<String, String>, owner: String?) {
        check(owner != null && PatientSession.currentKey(context) == owner)
        val id = receiptId(component, answers)
        val preferences = requireNotNull(PatientSession.preferences(context, "vedaahar_voice_answer_receipts", owner))
        val records = JSONObject(preferences.getString("receipts", "{}")!!)
        if (records.has(id)) {
            val old = records.getJSONObject(id)
            val choices = old.getJSONObject("answers")
            require(old.getString("component") == component &&
                choices.keys().asSequence().associateWith { choices.getString(it) } == answers)
            return // Identical confirmed choices are retained once; never replace an older receipt.
        }
        records.put(id, JSONObject().apply {
            put("schema_version", 1)
            put("component", component)
            put("answers", JSONObject(answers))
            put("recorded_at_millis", System.currentTimeMillis())
            put("source", "confirmed_in_voice_assessment_screen")
        })
        check(PatientSession.currentKey(context) == owner)
        check(preferences.edit().putString("receipts", records.toString()).commit())
    }
}
