package cn.sanyu.dictionary

import android.content.res.Resources

/** Paired examples are editorial notes. A Han spelling alone never determines the input language. */
internal data class Usage(val language: String, val word: String, val reading: String,
                          val meaning: String, val example: String)

internal fun Resources.comparisons(): Map<String, List<Usage>> = buildMap {
    for (line in getStringArray(R.array.contrasts)) {
        val columns = line.split('|')
        require(columns.size == 8 && columns.none { it.isBlank() })
        val ja = Usage("日语", columns[0], columns[1], columns[2], columns[3])
        val zh = Usage("中文", columns[4], columns[5], columns[6], columns[7])
        put(normalize(ja.word), listOf(ja, zh))
        if (ja.word != zh.word) put(normalize(zh.word), listOf(zh, ja))
    }
}

internal enum class Language(val title: String) {
    ZH("中文"), JA("日语"), EN("英语")
}

internal fun Sense.word(language: Language): String = when (language) {
    Language.ZH -> zh
    Language.JA -> ja
    Language.EN -> en
}

internal fun Sense.reading(language: Language): String = when (language) {
    Language.ZH -> pinyin
    Language.JA -> kana
    Language.EN -> ipa
}

// A common source line is safe only if each card matches it unambiguously.
// For example, 水 is a word in both languages, and an alias may match neither field.
internal fun List<Sense>.sharedHead(key: String): Language? {
    val head = firstOrNull() ?: return null
    val language = Language.entries.singleOrNull { normalize(head.word(it)) == key } ?: return null
    return language.takeIf { source ->
        all { sense ->
            sense.word(source) == head.word(source) && sense.reading(source) == head.reading(source) &&
                Language.entries.none { it != source && normalize(sense.word(it)) == key }
        }
    }
}

internal val Sense.authored: Boolean get() = ':' !in id || id.startsWith("expr:")

// Don't infer the direction of a reverse hit from its spelling, or join unrelated
// WordNet synonyms into a new translation. Those cases keep all fields together.
internal fun Sense.direction(key: String): Pair<Language, Language>? {
    if (label.startsWith("整词反查候选")) return null
    val pair = when (id.substringBefore(':')) {
        "wzj" -> Language.JA to Language.ZH
        "wjz" -> Language.ZH to Language.JA
        "wze" -> Language.EN to Language.ZH
        "wje" -> Language.EN to Language.JA
        "cc" -> Language.ZH to Language.EN
        "jm" -> Language.JA to Language.EN
        else -> return null
    }
    // JMdict may store a spelling with a bracketed reading, CC-CEDICT both scripts.
    val head = word(pair.first)
    val direct = when (id.substringBefore(':')) {
        "jm" -> head.split('；').any { chunk ->
            chunk.substringBefore('【').split('、').any { normalize(it) == key }
        }
        "cc" -> head.split('／').any { normalize(it) == key }
        else -> normalize(head) == key
    }
    return pair.takeIf { direct }
}
