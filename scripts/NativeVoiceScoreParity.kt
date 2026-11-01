import com.example.vedaahar.prakriti.generatePrakritiResult
import com.example.vedaahar.vikriti.generateVikritiResult
import com.example.vedaahar.agni.generateAgniResult
import com.google.gson.Gson
import com.google.gson.JsonParser

// Validation entry point only. Scores and questions come from the existing engines.
fun main() {
    val input = JsonParser.parseReader(System.`in`.reader(Charsets.UTF_8)).asJsonObject
    val answers = input.getAsJsonObject("answers")
    val stored = input.getAsJsonObject("device_results")
    require(answers.keySet().isNotEmpty())
    require(answers.keySet().all { it in setOf("prakriti", "vikriti", "agni") })
    fun choices(component: String): Map<String, String> =
        answers.getAsJsonObject(component).entrySet().associate { (id, value) ->
            require(value.isJsonPrimitive && value.asJsonPrimitive.isString)
            id to value.asString
        }
    fun integerChoices(component: String): Map<Int, String> = choices(component).mapKeys {
        require(it.key.toInt().toString() == it.key)
        it.key.toInt()
    }
    // Time is metadata, supplied to the existing optional engine parameters.
    fun completedAt(component: String) = stored.getAsJsonObject(component).get("completedAtMillis").asLong
    val results = linkedMapOf<String, Any>()
    val prakriti = if (answers.has("prakriti")) generatePrakritiResult(integerChoices("prakriti")) else null
    if (prakriti != null) results["prakriti"] = prakriti
    if (answers.has("vikriti")) {
        require(prakriti != null)
        results["vikriti"] = generateVikritiResult(choices("vikriti"), prakriti.prakritiType, completedAt("vikriti"))
    }
    if (answers.has("agni")) results["agni"] = generateAgniResult(integerChoices("agni"), completedAt("agni"))
    println(Gson().toJson(results))
}
