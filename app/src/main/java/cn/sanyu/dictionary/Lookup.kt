package cn.sanyu.dictionary

import java.text.Normalizer
import java.util.Locale

data class Sense(
    val id: String, val label: String,
    val zh: String, val pinyin: String,
    val en: String, val ipa: String,
    val ja: String, val kana: String
)

data class Results(val exact: Boolean, val senses: List<Sense>, val baseForms: List<String> = emptyList())

// Keep in sync with tools/build_dictionary.py. Preserve Han characters across languages.
fun normalize(text: String): String = buildString {
    for (c in Normalizer.normalize(text, Normalizer.Form.NFKC).lowercase(Locale.ROOT)) {
        when {
            c.isWhitespace() || c == '\'' || c == '’' -> continue
            c in 'ァ'..'ヶ' -> append(c - 0x60)
            else -> append(c)
        }
    }
}

// Reserve space for different translation directions before displaying further senses.
internal fun combine(key: String, results: List<Results>): Results {
    val exact = results.any { it.exact }
    val latin = key.firstOrNull() in 'a'..'z'
    val groups = results.filter { it.exact == exact }.flatMap { it.senses }
        .groupBy { it.id.substringBefore(':', "core") }
    val ordered = mutableListOf<Sense>()
    for (source in listOf("core", "expr", "pick")) ordered.addAll(groups[source].orEmpty())
    val priority = if (latin) listOf("wze", "wje", "wn", "cc", "jm")
        else if (key.length == 1 && key.first() in '一'..'鿿')
            listOf("wzz", "wjj", "wjz", "wzj", "cc", "jm", "wn", "cow", "wnja")
        else listOf("wzz", "wjj", "wzj", "wjz", "cc", "jm", "wn", "cow", "wnja")
    val sources = (priority + groups.keys).distinct().mapNotNull { source ->
        if (source in listOf("core", "expr", "pick")) return@mapNotNull null
        groups[source]?.sortedBy { s ->
            when {
                " · 古" in s.label || " · 旧" in s.label || " · 罕" in s.label -> 3
                source == "cc" && (s.en.startsWith("surname ") || s.en.startsWith("variant of ") ||
                    s.en.startsWith("old variant of ") || s.en.startsWith("used in ")) -> 3
                source != "wn" -> 0
                s.zh.isNotEmpty() && s.ja.isNotEmpty() -> 0
                s.zh.isNotEmpty() || s.ja.isNotEmpty() -> 1
                else -> 2
            }
        }
    }
    sources.forEach { ordered.add(it.first()) }
    sources.forEach { ordered.addAll(it.drop(1)) }
    return Results(exact, if (exact) ordered else ordered.take(5))
}
