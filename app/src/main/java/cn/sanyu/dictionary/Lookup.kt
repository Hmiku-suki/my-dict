package cn.sanyu.dictionary

import java.text.Normalizer
import java.util.Locale

data class Sense(
    val id: String, val label: String,
    val zh: String, val pinyin: String,
    val en: String, val ipa: String,
    val ja: String, val kana: String
)

data class Results(val exact: Boolean, val senses: List<Sense>)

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

// An exact match in any pack suppresses suggestions from every other pack.
internal fun combine(key: String, results: List<Results>): Results {
    val exact = results.any { it.exact }
    val latin = key.firstOrNull() in 'a'..'z'
    val ordered = results.filter { it.exact == exact }.flatMap { it.senses }.sortedBy {
        when {
            ':' !in it.id -> 0 // hand-aligned trilingual entries
            it.id.startsWith("cc:") || it.id.startsWith("jm:") -> if (latin) 2 else 1
            it.zh.isNotEmpty() && it.ja.isNotEmpty() -> 1
            it.zh.isNotEmpty() || it.ja.isNotEmpty() -> 2
            else -> 3
        }
    }
    return Results(exact, if (exact) ordered else ordered.take(5))
}
