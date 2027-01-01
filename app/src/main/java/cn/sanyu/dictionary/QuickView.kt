package cn.sanyu.dictionary

import android.content.res.Resources

/** Paired examples are editorial notes. A Han spelling alone never determines the input language. */
internal data class Usage(val language: String, val word: String, val reading: String,
                          val meaning: String, val example: String, val english: String)

internal fun Resources.comparisons(): Map<String, List<Usage>> = buildMap {
    for (line in getStringArray(R.array.contrasts)) {
        val columns = line.split('|')
        require(columns.size == 10 && columns.none { it.isBlank() })
        val ja = Usage("日语", columns[0], columns[1], columns[2], columns[3], columns[8])
        val zh = Usage("中文", columns[4], columns[5], columns[6], columns[7], columns[9])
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
    if (complete || label.startsWith("整词反查候选")) return null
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

// Keep the matched spelling and its permitted reading together. Full view lists every variant.
internal fun Sense.shortJapanese(key: String): Pair<String, String> {
    if (!id.startsWith("jm:")) return ja to kana
    val choices = ja.split('；')
    val group = choices.firstOrNull { part ->
        part.split('【', '】', '、').any { normalize(it) == key }
    } ?: choices.first()
    val forms = group.substringBefore('【').split('、')
    val readings = group.substringAfter('【', "").substringBefore('】').split('、')
    fun preferred(parts: List<String>) = parts.firstOrNull { normalize(it) == key } ?: parts.first()
    return preferred(forms) to preferred(readings)
}

internal fun Sense.summaryForm(language: Language, key: String): Pair<String, String> =
    if (language == Language.JA) shortJapanese(key) else word(language) to reading(language)

private fun usageTag(text: String) = when (text) {
    "noun (common) (futsuumeishi)" -> "名词"
    "adjectival nouns or quasi-adjectives (keiyodoshi)" -> "形容动词"
    "adjective (keiyoushi)" -> "形容词"
    "interjection (kandoushi)" -> "感叹词"
    "colloquial" -> "口语"
    "expression (phrase, clause, etc.)" -> "常用表达"
    "idiomatic expression" -> "惯用语"
    "adverb (fukushi)" -> "副词"
    "transitive verb" -> "他动词"
    "intransitive verb" -> "自动词"
    "Ichidan verb" -> "一段动词"
    "word usually written using kana alone" -> "通常写作假名"
    "noun or participle which takes the aux. verb suru" -> "可接する"
    "nouns which may take the genitive case particle 'no'" -> "可接の"
    "honorific or respectful (sonkeigo) language" -> "尊敬语"
    "slang" -> "俚语"
    "archaic" -> "古语"
    "rare term" -> "少用"
    else -> text
}

// Preserve useful register, subject and usage notes without displaying provider branding.
internal val Sense.caption: String get() {
    if (authored) return label
    val detail = label.substringAfter(" · ", "")
    return when {
        label.startsWith("整词反查候选") -> "整词反查候选"
        id.startsWith("jm:") -> detail.split(" · ").joinToString(" · ", transform = ::usageTag)
        id.startsWith("cc:") -> ""
        id.startsWith("wz") || id.startsWith("wj") || id.startsWith("wt") -> detail.substringAfter(" · ", "")
        else -> detail
    }
}

// A qualifier in brackets can add detail to an already displayed translation.
// Keep all the original notes and attribution links under All.
private fun String.equivalent() = substringBefore('（').substringBefore(" (").removeSuffix("。")

private fun Sense.covers(other: Sense): Boolean {
    if (!complete || other.authored || other.label.startsWith("整词反查候选")) return false
    if (listOf(other.zh, other.en, other.ja).count { it.isNotEmpty() } < 2) return false
    return (other.zh.isEmpty() || other.zh.substringBefore('／').equivalent() in
        zh.split('、', '／').map { it.equivalent() }) &&
        (other.ja.isEmpty() || matchesJapanese(normalize(other.ja.removeSuffix("。")))) &&
        (other.en.isEmpty() || other.en.equivalent() in en.split(" / ", ", ").map { it.equivalent() })
}

internal fun List<Sense>.overview(key: String): List<Sense> {
    val top = take(3)
    // When the input explicitly contains kana, prefer one aligned explanation
    // over additional bilingual paraphrases. Han-only queries can span languages.
    val focus = key.any { it in 'ぁ'..'ゖ' } && top.any { it.complete && it.matchesJapanese(key) }
    return top.filterIndexed { index, s ->
        // Keep distinct senses of a single entry, even if only the notes differ.
        (!focus || s.complete) && top.withIndex().none { (i, candidate) ->
            (!s.complete || i < index) && candidate.id.substringBefore(':') != s.id.substringBefore(':') &&
                candidate.covers(s)
        }
    }
}
