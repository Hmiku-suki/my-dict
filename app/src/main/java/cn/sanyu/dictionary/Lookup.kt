package cn.sanyu.dictionary

import java.text.Normalizer
import java.util.Locale

enum class InputLanguage {
    AUTO, ZH, JA, EN
}

data class Sense(
    val id: String, val label: String,
    val zh: String, val pinyin: String,
    val en: String, val ipa: String,
    val ja: String, val kana: String
)

internal val Sense.complete get() = zh.isNotBlank() && ja.isNotBlank() && en.isNotBlank()

// Keep machine-assisted completions visible without promoting them above
// the original headword or changing which inflection wins.
internal val Sense.rankedComplete get() = complete && !label.endsWith(" · 参考补译")

// A Chinese gloss may be a lookup key too. It is not proof of a Japanese headword hit.
internal fun Sense.matchesJapanese(key: String): Boolean =
    ja.split('；', '【', '】', '、').any { it.isNotEmpty() && normalize(it) == key }

private val combiningMarks = Regex("\\p{M}+")

internal fun stripToneMarks(text: String): String {
    val decomposed = Normalizer.normalize(text, Normalizer.Form.NFD)
    return combiningMarks.replace(decomposed, "").replace('ü', 'v').replace('Ü', 'v')
}

internal fun Sense.matchesChinese(key: String): Boolean {
    if (zh.split('／', '；', '、').any { it.isNotEmpty() && normalize(it) == key }) return true
    if (pinyin.isBlank()) return false
    val plainKey = normalize(stripToneMarks(key)).filter { it !in '1'..'5' }
    if (plainKey.isEmpty()) return false
    return pinyin.split('／', '；', ',', '、').any { part ->
        val plain = normalize(stripToneMarks(part)).filter { it !in '1'..'5' }
        plain == plainKey
    }
}

internal fun Sense.matchesEnglish(key: String): Boolean =
    en.split(", ", "; ", " / ").any { it.isNotEmpty() && normalize(it) == key }

private fun Sense.inputLanguageRank(key: String, language: InputLanguage): Int {
    if (language == InputLanguage.AUTO) return 0
    val source = id.substringBefore(':', "core")
    val curated = source in setOf("core", "expr", "pick")
    val hitZh = matchesChinese(key)
    val hitJa = matchesJapanese(key) || normalize(kana) == key
    val hitEn = matchesEnglish(key)
    return when (language) {
        InputLanguage.ZH -> when {
            curated && (hitZh || (!hitJa && !hitEn)) -> 0
            source in setOf("wzz", "wjz", "cc", "wtz", "cow") && (hitZh || normalize(zh) == key) -> 0
            hitZh && !hitEn && !hitJa -> 0
            source in setOf("wzz", "wjz", "cc", "wtz", "cow") -> 1
            !hitJa && !hitEn -> 1
            else -> 2
        }
        InputLanguage.JA -> when {
            curated && (hitJa || (!hitZh && !hitEn)) -> 0
            source in setOf("wjj", "wzj", "jm", "wtj", "wnja") && hitJa -> 0
            hitJa && !hitEn && !hitZh -> 0
            source in setOf("wjj", "wzj", "jm", "wtj", "wnja") -> 1
            !hitZh && !hitEn -> 1
            else -> 2
        }
        InputLanguage.EN -> when {
            curated && (hitEn || (!hitZh && !hitJa)) -> 0
            source in setOf("wze", "wje", "wn") && hitEn -> 0
            hitEn -> 0
            source in setOf("wze", "wje", "wn") -> 1
            !hitZh && !hitJa -> 1
            else -> 2
        }
        InputLanguage.AUTO -> 0
    }
}

data class Results(
    val exact: Boolean,
    val senses: List<Sense>,
    val baseForms: List<String> = emptyList(),
    // Non-literal matches retain the exact spelling that was actually looked up.
    val matchedForm: String? = null,
    val suggestions: List<String> = emptyList()
) {
    internal val resolved get() = exact || matchedForm != null || baseForms.isNotEmpty()

    // Suggestions may represent different headwords. Group only resolved matches.
    internal val meanings by lazy {
        if (resolved) senses.groupMeanings() else senses.map { Meaning(it) }
    }
}

// Only the search worker accesses the result cache. First visits can use all
// free slots, but only a second lookup moves an entry into the protected LRU.
internal class ResultCache {
    private val recent = LinkedHashMap<String, Results>()
    private val frequent = LinkedHashMap<String, Results>(16, 0.75f, true)

    private var misses = 0

    operator fun get(key: String): Results? {
        frequent[key]?.let {
            misses = 0
            return it
        }
        val value = recent.remove(key) ?: return null
        misses = 0
        frequent[key] = value
        if (frequent.size > 8) {
            val oldest = frequent.keys.first()
            recent[oldest] = frequent.remove(oldest)!!
        }
        return value
    }

    fun recordMiss(key: String, result: Results) {
        if (result.senses.size > 10) return
        // Release stale protected slots after 48 consecutive misses.
        // Otherwise a new set of 32 words could keep evicting itself forever.
        if (frequent.isNotEmpty() && ++misses >= 48) frequent.clear()
        recent[key] = result
        if (recent.size + frequent.size > 32) recent.remove(recent.keys.first())
    }

    fun clear() {
        recent.clear()
        frequent.clear()
        misses = 0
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

// Prioritize a few everyday homophones, keeping an alternative spelling
// ahead of a second definition of the same spelling. These are display hints
// only for exact readings, never aliases or new translations.
internal val commonReadings = mapOf(
    "すき" to listOf("好き", "隙"), "よむ" to listOf("読む", "詠む"),
    "みる" to listOf("見る", "診る"), "きく" to listOf("聞く", "効く", "菊"),
    "みず" to listOf("水"), "いく" to listOf("行く"), "きょう" to listOf("今日", "京"),
    "にほん" to listOf("日本", "二本"), "かく" to listOf("書く", "描く"),
    "いい" to listOf("いい"), "よい" to listOf("良い", "酔い", "宵"),
    "はし" to listOf("橋", "箸", "端"), "かみ" to listOf("紙", "神", "髪"),
    "あつい" to listOf("暑い", "熱い", "厚い"), "あめ" to listOf("雨", "飴"),
    "かえる" to listOf("帰る", "変える", "蛙"), "きる" to listOf("着る", "切る"),
    "あう" to listOf("会う", "合う"), "あく" to listOf("開く", "悪", "灰汁"),
    "とる" to listOf("取る", "撮る", "採る"), "たかい" to listOf("高い", "他界")
)

internal val Sense.japaneseHead get() = ja.substringBefore('【').substringBefore('、').substringBefore('；')

// Reserve space for different translation directions before displaying further senses.
internal fun combine(
    key: String,
    results: List<Results>,
    language: InputLanguage = InputLanguage.AUTO
): Results {
    val exact = results.any { it.exact }
    val latin = key.firstOrNull() in 'a'..'z'
    val groups = results.filter { it.exact == exact }.flatMap { it.senses }
        .groupBy { if (it.label.startsWith("整词反查候选") || exact && it.isReverse(key)) "reverse" else it.id.substringBefore(':', "core") }
    val ordered = mutableListOf<Sense>()
    fun List<Sense>.preferLanguage(): List<Sense> =
        if (language == InputLanguage.AUTO) this
        else sortedBy { it.inputLanguageRank(key, language) }

    ordered.addAll(groups["core"].orEmpty().preferLanguage())
    val usage = groups["expr"].orEmpty().sortedBy { it.usageRank(key) }.preferLanguage()
    // Keep non-name meanings ahead of transliterations when they share a spelling.
    ordered.addAll(usage)
    ordered.addAll(groups["pick"].orEmpty().preferLanguage())
    val curated = ordered.size
    val priority = when (language) {
        InputLanguage.ZH -> listOf("wzz", "wjz", "cc", "wtz", "cow", "wn", "wjj", "wzj", "jm", "wnja", "wze", "wje")
        InputLanguage.JA -> listOf("wjj", "wzj", "jm", "wtj", "wnja", "wn", "wzz", "wjz", "cc", "cow", "wze", "wje")
        InputLanguage.EN -> listOf("wze", "wje", "wn", "cc", "jm", "wzz", "wjj", "wzj", "wjz", "cow", "wnja")
        InputLanguage.AUTO -> if (latin) listOf("wze", "wje", "wn", "cc", "jm")
            else if (key.length == 1 && key.first() in '一'..'鿿')
                listOf("wzz", "wjj", "wjz", "wzj", "cc", "jm", "wn", "cow", "wnja")
            else listOf("wzz", "wjj", "wzj", "wjz", "cc", "jm", "wn", "cow", "wnja")
    }
    val sources = (priority + groups.keys).distinct().mapNotNull { source ->
        if (source in listOf("core", "expr", "pick", "reverse")) return@mapNotNull null
        groups[source]?.sortedBy { s ->
            when {
                " · 古" in s.label || " · 旧" in s.label || " · 罕" in s.label -> 3
                source == "cc" && (s.en.startsWith("surname ") || s.en.startsWith("variant of ") ||
                    s.en.startsWith("old variant of ") || s.en.startsWith("used in ")) -> 3
                source != "wn" -> 0
                // Original three-way synset links outrank inferred translations.
                s.rankedComplete && !s.label.endsWith(" · 补译") -> 0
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
        val lead = when (language) {
            InputLanguage.EN -> ordered.take(3).firstOrNull { it.rankedComplete && it.id.startsWith("wn:") }
            InputLanguage.ZH -> groups["cc"]?.firstOrNull { it.complete && it.matchesChinese(key) }
                ?: groups["wtz"]?.firstOrNull()
                ?: groups["wzz"]?.firstOrNull { it.complete }
                ?: groups["wjz"]?.firstOrNull { it.complete }
                ?: groups["wn"]?.firstOrNull { it.rankedComplete && it.matchesChinese(key) }
            InputLanguage.JA -> groups["jm"]?.firstOrNull { it.complete && it.matchesJapanese(key) }
                ?: groups["wtj"]?.firstOrNull()
                ?: groups["wjj"]?.firstOrNull { it.complete }
                ?: groups["wzj"]?.firstOrNull { it.complete }
                ?: groups["wn"]?.firstOrNull { it.rankedComplete && it.matchesJapanese(key) }
            InputLanguage.AUTO -> if (latin) ordered.take(3).firstOrNull { it.rankedComplete && it.id.startsWith("wn:") }
                else groups["jm"]?.firstOrNull { it.complete && it.matchesJapanese(key) }
                    ?: groups["wtz"]?.firstOrNull() ?: groups["wtj"]?.firstOrNull()
                    ?: groups["wn"]?.firstOrNull { it.rankedComplete }
        }
        if (lead != null && (language != InputLanguage.AUTO || kana || curated == 0 || lead in ordered.take(3))) {
            ordered.remove(lead)
            ordered.add(curated, lead)
        }
        if (language == InputLanguage.AUTO || language == InputLanguage.JA) {
            val spellings = commonReadings[key]
            if (spellings != null) {
                var position = curated
                for (head in spellings) {
                    val match = groups["jm"]?.firstOrNull { it.japaneseHead == head && it.complete &&
                        it.matchesJapanese(key) && "存疑" !in it.zh && "暂译" !in it.zh } ?: continue
                    ordered.remove(match)
                    ordered.add(position++, match)
                }
            }
        }
        if (language == InputLanguage.AUTO && !kana && !latin && curated == 0 && lead != null) {
            val chinese = ordered.firstOrNull { it.id.startsWith("cc:") &&
                it.zh.split('／').any { form -> normalize(form) == key } }
            if (chinese != null && chinese !in ordered.take(3)) {
                ordered.remove(chinese)
                ordered.add(2, chinese)
            }
        }
    }
    if (language != InputLanguage.AUTO && exact) {
        val ranked = ordered.sortedBy { it.inputLanguageRank(key, language) }
        ordered.clear()
        ordered.addAll(ranked)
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
