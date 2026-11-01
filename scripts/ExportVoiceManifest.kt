import com.example.vedaahar.prakriti.prakritiQuestions
import com.example.vedaahar.vikriti.vikritiQuestions
import com.example.vedaahar.vikriti.vikritiAnswerOptions
import com.example.vedaahar.agni.agniQuestions

// Executes the existing pure Kotlin banks. No question literals or score mappings.
private fun quoted(value: String): String = buildString {
    append('"')
    value.forEach { c ->
        when (c) {
            '"' -> append("\\\"")
            '\\' -> append("\\\\")
            '\n' -> append("\\n")
            '\r' -> append("\\r")
            '\t' -> append("\\t")
            else -> if (c.code < 32) append("\\u%04x".format(c.code)) else append(c)
        }
    }
    append('"')
}

private fun option(id: String, label: String) = "{\"id\":${quoted(id)},\"label\":${quoted(label)}}"
private fun question(id: String, text: String, options: List<String>) =
    "{\"id\":${quoted(id)},\"prompt\":${quoted(text)},\"options\":[${options.joinToString(",") }]}"

fun main() {
    val components = listOf(
        "prakriti" to prakritiQuestions.map { q -> question(q.id.toString(), q.text, q.options.map { option(it.id, it.text) }) },
        "vikriti" to vikritiQuestions.map { q -> question(q.id, q.text, vikritiAnswerOptions.map { option(it.id, it.label) }) },
        "agni" to agniQuestions.map { q -> question(q.id.toString(), q.text, q.options.map { option(it.id, it.text) }) }
    )
    println(components.joinToString(prefix = "[", postfix = "]") { (id, questions) ->
        "{\"id\":${quoted(id)},\"questions\":[${questions.joinToString(",")}]}"
    })
}
