package cn.sanyu.dictionary

/** Keep every record intact, including the article links and less common spellings. */
internal data class Meaning(val primary: Sense, val variants: List<Sense> = emptyList())

private data class Gloss(val zh: String, val ja: String, val en: String) {
    val languages get() = listOf(zh, ja, en).count { it.isNotBlank() }
}

private val parts = mapOf(
    "noun (common) (futsuumeishi)" to "名", "名词" to "名", "名" to "名",
    "adjective (keiyoushi)" to "形", "形容词" to "形", "形" to "形",
    "动词" to "动", "动" to "动", "副词" to "副", "副" to "副",
    "adverb (fukushi)" to "副", "熟语" to "熟语", "谚语" to "谚语", "惯用语" to "惯用语"
)

// Mirror the usage tags in tools/wiki_lexicon.py. Keep a marked sense apart
// from a neutral one even when the translated text happens to coincide.
private val qualifiers = setOf(
    "古", "旧", "罕", "俚", "口", "粗俗", "贬", "比喻", "方言", "敬", "礼貌", "书面", "非正式",
    "archaic", "obsolete term", "rare term", "colloquialism", "slang", "honorific or respectful (sonkeigo) language",
    "derogatory", "vulgar expression or word", "figuratively", "organization name", "place name", "surname"
)

private fun partOfSpeech(words: List<String>): String? {
    return words.firstNotNullOfOrNull { parts[it] }
        ?: if (words.any { " verb" in it }) "动" else null
}

private class Candidate(val sense: Sense) {
    val source = sense.id.substringBefore(':', "core")
    // Match whole glosses, never a shared token inside a definition. Keep qualifiers
    // and English case (e.g. May vs may). Only CC-CEDICT pairs the two scripts with ／.
    val gloss = Gloss(
        (if (source == "cc") sense.zh.substringBefore('／') else sense.zh).removeSuffix("。"),
        (if (source == "jm") sense.ja.substringBefore('【').substringBefore('、') else sense.ja).removeSuffix("。"),
        sense.en
    )
    val reading = sense.kana.ifBlank {
        if (source == "jm") sense.ja.substringAfter('【', "").substringBefore('】') else ""
    }
    private val tags = sense.label.split(" · ")
    private val part = partOfSpeech(tags)
    private val usage = tags.filter { it in qualifiers }.toSet()
    val protected = sense.label.startsWith("整词反查候选") || "存疑" in sense.zh || "暂译" in sense.zh

    fun agrees(other: Candidate): Boolean {
        fun compatible(a: String, b: String) = a.isEmpty() || b.isEmpty() || a == b
        return usage == other.usage && (part == null || other.part == null || part == other.part) &&
            compatible(reading, other.reading) && compatible(sense.pinyin, other.sense.pinyin) &&
            compatible(sense.ipa, other.sense.ipa)
    }
}

private class Cluster(val first: Candidate) {
    val members = mutableListOf(first)
    fun accepts(item: Candidate) = members.all { item.source != it.source && item.agrees(it) }
    fun meaning() = Meaning(first.sense, members.drop(1).map { it.sense })
}

/** Two passes make the decision independent of whether a bilingual entry ranks
 * above its complete counterpart. A shared pair with two possible completions
 * never proves which meaning a bilingual entry belongs to. */
internal fun List<Sense>.groupMeanings(): List<Meaning> {
    if (size < 2) return map { Meaning(it) }
    val items = map(::Candidate)
    val index = mutableMapOf<Gloss, MutableList<Cluster>>()
    val chosen = mutableMapOf<Candidate, Cluster>()
    fun register(key: Gloss, c: Cluster) { index.getOrPut(key) { mutableListOf() }.add(c) }
    for (item in items) {
        if (!item.sense.complete || item.protected) continue
        val g = item.gloss
        val match = index[g]?.singleOrNull()?.takeIf { it.accepts(item) }
        if (match != null) {
            match.members.add(item)
            chosen[item] = match
        } else {
            val owner = Cluster(item)
            register(g, owner)
            register(g.copy(zh = ""), owner)
            register(g.copy(ja = ""), owner)
            register(g.copy(en = ""), owner)
            chosen[item] = owner
        }
    }
    for (item in items) {
        if (item.protected || item.gloss.languages != 2) continue
        val options = index[item.gloss]
        if (options == null) {
            // Bilingual duplicates are also safe to group when both whole fields
            // agree. Never complete a missing field from another bilingual card.
            val owner = Cluster(item)
            register(item.gloss, owner)
            chosen[item] = owner
        } else {
            val match = options.singleOrNull() ?: continue
            if (match.accepts(item)) {
                match.members.add(item)
                chosen[item] = match
            } else if (!match.first.sense.complete) {
                // Multiple interpretations of an incomplete pair make it ambiguous.
                val owner = Cluster(item)
                register(item.gloss, owner)
                chosen[item] = owner
            }
        }
    }
    // Anchor a group at its first ranked member, even when its fuller card came later.
    val emitted = mutableSetOf<Cluster>()
    return buildList {
        for (item in items) {
            val group = chosen[item]
            if (group == null) add(Meaning(item.sense))
            else if (emitted.add(group)) add(group.meaning())
        }
    }
}

// Only promote a complete article for the actual headword. A reverse translation,
// a fragment in a definition or a possible reading is not enough.
private fun Sense.previewHead(key: String): Boolean {
    if (!complete || label.startsWith("整词反查候选") || "存疑" in zh || "暂译" in zh ||
        label.split(" · ").any { it in setOf("古", "旧", "罕", "archaic", "rare term", "obsolete term") }) return false
    return when (id.substringBefore(':')) {
        "wze", "wje" -> normalize(en) == key
        "wn" -> en.split(", ").any { normalize(it) == key }
        "cc" -> zh.split('／').any { normalize(it) == key } &&
            !en.startsWith("surname ") && !en.startsWith("variant of ") && !en.startsWith("see ")
        "wjz" -> normalize(zh) == key
        "wzj" -> normalize(ja) == key
        "jm" -> matchesJapanese(key)
        else -> false
    }
}

internal fun List<Meaning>.summary(key: String): List<Sense> {
    val top = take(3).map { it.primary }
    if (top.none { it.complete } && size > 3) {
        val alternative = asSequence().drop(3).map { it.primary }.firstOrNull { it.previewHead(key) }
        // Preserve the first two readings, and never reorder the full results.
        if (alternative != null) return top.take(2) + alternative
    }
    if (key.none { it in 'ぁ'..'ゖ' }) return top
    fun Sense.direct() = complete && (matchesJapanese(key) || normalize(kana) == key)
    if (top.none { it.direct() }) return top

    // A reading can be indexed as a synonym, too. Show the directly matched
    // cards and authored uses first. Avoid repeating an identical translation
    // of the same written form in the preview only.
    val visible = top.filter { it.direct() || it.complete && (':' !in it.id || it.id.startsWith("expr:")) }
        .distinctBy { it.japaneseHead to it.zh }
    commonReadings[key]?.let { forms ->
        if (visible.first().japaneseHead in forms) {
            // Choose the next spelling only in the preview. Lemma validation
            // still needs the original headword priority (よむ → 読む).
            val otherHeads = asSequence().drop(3).map { it.primary }.filter {
                it.id.startsWith("jm:") && it.japaneseHead in forms && it.direct() &&
                    "存疑" !in it.zh && "暂译" !in it.zh
            }
            return (visible.asSequence() + otherHeads).filter { it.japaneseHead in forms }
                .distinctBy { it.japaneseHead }.take(forms.size).toList()
        }
    }
    if (visible.size > 1) return visible
    // Fill a repeated gloss (高い = 高) with the next distinct meaning
    // (高い = 昂贵) from the same headword. Don't fill spare slots with noise.
    val first = visible.first()
    val second = asSequence().drop(3).map { it.primary }.firstOrNull {
        it.id.startsWith("jm:") && it.japaneseHead == first.japaneseHead &&
            it.zh != first.zh && it.direct() && "存疑" !in it.zh && "暂译" !in it.zh
    }
    return if (second == null) visible else visible + second
}
