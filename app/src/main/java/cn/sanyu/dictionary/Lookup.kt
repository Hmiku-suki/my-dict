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

// The index returns exact keys first. Collapse alternative spellings of one sense.
fun selectResults(key: String, rows: List<Pair<String, Sense>>): Results {
    val exact = rows.firstOrNull()?.first == key
    val matches = if (exact) rows.takeWhile { it.first == key } else rows
    val senses = matches.map { it.second }.distinctBy { it.id }
    return Results(exact, if (exact) senses else senses.take(5))
}
