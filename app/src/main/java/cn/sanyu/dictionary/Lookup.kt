package cn.sanyu.dictionary

import java.text.Normalizer
import java.util.Locale

data class Sense(
    val id: String, val label: String,
    val zh: String, val pinyin: String,
    val en: String, val ipa: String,
    val ja: String, val kana: String
)

internal val Sense.complete get() = zh.isNotBlank() && ja.isNotBlank() && en.isNotBlank()

// A Chinese gloss may be a lookup key too. It is not proof of a Japanese headword hit.
internal fun Sense.matchesJapanese(key: String): Boolean =
    ja.split('；', '【', '】', '、').any { it.isNotEmpty() && normalize(it) == key }

data class Results(val exact: Boolean, val senses: List<Sense>, val baseForms: List<String> = emptyList()) {
    // Suggestions may represent different headwords. Group only resolved matches.
    internal val meanings by lazy {
        if (exact || baseForms.isNotEmpty()) senses.groupMeanings() else senses.map { Meaning(it) }
    }
}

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

// A reverse hit displays the original article, not an asserted equivalent in both directions.
internal fun Sense.isReverse(key: String): Boolean {
    val gloss = when {
        id.startsWith("wzj:") -> zh
        id.startsWith("wjz:") -> ja
        else -> return false
    }
    if (gloss.length !in 2..10) return false
    val head = if (id.startsWith("wzj:")) ja else zh
    return normalize(gloss.removeSuffix("。").removeSuffix(".")) == key && normalize(head) != key
}

internal fun Sense.reverseCandidate() = copy(label = "整词反查候选 · $label")

private fun Sense.usageRank(key: String): Int = when {
    "人名音译" in label -> 3
    key == normalize(zh) || key == normalize(ja) || key == normalize(en) -> 0
    key == normalize(kana) -> 2
    else -> 1
}

// Reserve space for different translation directions before displaying further senses.
internal fun combine(key: String, results: List<Results>): Results {
    val exact = results.any { it.exact }
    val latin = key.firstOrNull() in 'a'..'z'
    val groups = results.filter { it.exact == exact }.flatMap { it.senses }
        .groupBy { if (it.label.startsWith("整词反查候选") || exact && it.isReverse(key)) "reverse" else it.id.substringBefore(':', "core") }
    val ordered = mutableListOf<Sense>()
    ordered.addAll(groups["core"].orEmpty())
    val usage = groups["expr"].orEmpty().sortedBy { it.usageRank(key) }
    // Keep non-name meanings ahead of transliterations when they share a spelling.
    ordered.addAll(usage)
    ordered.addAll(groups["pick"].orEmpty())
    val curated = ordered.size
    val priority = if (latin) listOf("wze", "wje", "wn", "cc", "jm")
        else if (key.length == 1 && key.first() in '一'..'鿿')
            listOf("wzz", "wjj", "wjz", "wzj", "cc", "jm", "wn", "cow", "wnja")
        else listOf("wzz", "wjj", "wzj", "wjz", "cc", "jm", "wn", "cow", "wnja")
    val sources = (priority + groups.keys).distinct().mapNotNull { source ->
        if (source in listOf("core", "expr", "pick", "reverse")) return@mapNotNull null
        groups[source]?.sortedBy { s ->
            when {
                " · 古" in s.label || " · 旧" in s.label || " · 罕" in s.label -> 3
                source == "cc" && (s.en.startsWith("surname ") || s.en.startsWith("variant of ") ||
                    s.en.startsWith("old variant of ") || s.en.startsWith("used in ")) -> 3
                source != "wn" -> 0
                // Original three-way synset links outrank inferred translations.
                s.complete && !s.label.endsWith(" · 补译") -> 0
                s.zh.isNotEmpty() || s.ja.isNotEmpty() -> 1
                else -> 2
            }
        }
    }
    sources.forEach { ordered.add(it.first()) }
    sources.forEach { ordered.addAll(it.drop(1)) }
    // Keep a direct Chinese reading for shared Han spellings, and an English
    // headword for Latin queries. A translation match alone can be ambiguous.
    if (exact && curated < 3) {
        val kana = key.any { it in 'ぁ'..'ゖ' }
        val lead = if (latin) ordered.take(3).firstOrNull { it.complete && it.id.startsWith("wn:") }
            else groups["jm"]?.firstOrNull { it.complete && it.matchesJapanese(key) }
                ?: groups["wtz"]?.firstOrNull() ?: groups["wtj"]?.firstOrNull()
                ?: groups["wn"]?.firstOrNull { it.complete }
        if (lead != null && (kana || curated == 0 || lead in ordered.take(3))) {
            ordered.remove(lead)
            ordered.add(curated, lead)
        }
        if (!kana && !latin && curated == 0 && lead != null) {
            val chinese = ordered.firstOrNull { it.id.startsWith("cc:") &&
                it.zh.split('／').any { form -> normalize(form) == key } }
            if (chinese != null && chinese !in ordered.take(3)) {
                ordered.remove(chinese)
                ordered.add(2, chinese)
            }
        }
    }
    // Protect the first three senses and the original article links in both directions.
    val reverse = groups["reverse"].orEmpty().map { if (exact) it.reverseCandidate() else it }
    if (reverse.isNotEmpty()) {
        val firstZh = ordered.indexOfFirst { it.id.startsWith("wzj:") }
        val firstJa = ordered.indexOfFirst { it.id.startsWith("wjz:") }
        val position = maxOf(3, firstZh + 1, firstJa + 1).coerceAtMost(ordered.size)
        ordered.add(position, reverse.first())
        ordered.addAll(reverse.drop(1))
    }
    return Results(exact, if (exact) ordered else ordered.take(5))
}
