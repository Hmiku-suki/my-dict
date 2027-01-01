package cn.sanyu.dictionary

private data class Form(val word: String, val tag: String)
private val iRow = "いきぎしちにびみり"
private val aRow = "わかがさたなばまら"
private val endings = "うくぐすつぬぶむる"
private val polite = listOf("ませんでした", "ました", "ません", "ましょう", "ます", "たい", "たかった")
private val negative = listOf("なかった", "なくて", "ない")
private val adjectival = listOf("くなかった", "くありません", "かったです", "くない", "かった", "くて")
private val teForms = listOf("ていませんでした", "ていました", "ています", "ている", "ていた", "てください", "て", "た")

private fun japanese(word: String): List<Form> = buildList {
    fun base(text: String, tag: String) {
        if (text.length >= 2 && text != word) add(Form(text, tag))
    }
    fun stem(text: String, row: String) {
        if (text.isEmpty()) return
        val index = row.indexOf(text.last())
        if (index >= 0) base(text.dropLast(1) + endings[index], "Godan")
        if (text.endsWith("し")) {
            base(text.dropLast(1) + "する", "suru")
            base(text.dropLast(1), "suru")
        }
        if (text.endsWith("き") || text.endsWith("こ")) base(text.dropLast(1) + "くる", "Kuru")
        base(text + "る", if (text.endsWith("来")) "Kuru" else "Ichidan")
    }
    adjectival.firstOrNull(word::endsWith)?.let { base(word.removeSuffix(it) + "い", "keiyoushi") }
    polite.firstOrNull(word::endsWith)?.let { stem(word.removeSuffix(it), iRow) }
    negative.firstOrNull(word::endsWith)?.let { stem(word.removeSuffix(it), aRow) }
    for (suffix in teForms) {
        val voiced = (if (suffix.first() == 'た') "だ" else "で") + suffix.drop(1)
        val isVoiced = word.endsWith(voiced)
        if (!isVoiced && !word.endsWith(suffix)) continue
        val text = word.dropLast(suffix.length)
        val root = text.dropLast(1)
        if (isVoiced) {
            if (text.endsWith("ん")) for (c in "むぶぬ") base(root + c, "Godan")
            if (text.endsWith("い")) base(root + "ぐ", "Godan")
        } else {
            when (text.lastOrNull()) {
                'っ' -> {
                    for (c in "うつる") base(root + c, "Godan")
                    if (root.endsWith("行") || root == "い") base(root + "く", "Iku")
                }
                'い' -> base(root + "く", "Godan")
                'し' -> {
                    base(root + "す", "Godan")
                    base(root + "する", "suru")
                    base(root, "suru")
                }
            }
            if (text.endsWith("き")) base(root + "くる", "Kuru")
            base(text + "る", if (text.endsWith("来")) "Kuru" else "Ichidan")
        }
        break
    }
    // Mixed kanji/kana stems occur in clipped text. Keep only POS-checked suggestions.
    if (word.any { it in '一'..'鿿' } && word.any { it in 'ぁ'..'ゖ' }) {
        base(word + "る", "Ichidan")
        base(word + "る", "Godan")
        base(word + "い", "keiyoushi")
        val eIndex = "えけげせてねべめれ".indexOf(word.last())
        if (eIndex >= 0) base(word.dropLast(1) + endings[eIndex], "Godan")
        // Some Japanese tokenizers remove the entire final syllable of a godan verb.
        // Require a mixed-script stem and a matching JMdict part of speech below.
        for (ending in "くすうむ") base(word + ending, "Godan")
    } else if (word.length >= 3 && word.all { it in 'ぁ'..'ゖ' }) {
        base(word + "い", "keiyoushi")
        base(word + "る", "Ichidan")
        base(word + "く", "Godan")
    }
}

private fun english(word: String): List<Form> = buildList {
    if (word.length < 4) return@buildList
    fun base(text: String, tag: String) {
        if (text.length > 1) add(Form(text, tag))
    }
    if (word.endsWith("ies")) base(word.dropLast(3) + "y", "nv")
    if (word.endsWith("ied")) base(word.dropLast(3) + "y", "v")
    if (word.endsWith("es")) base(word.dropLast(2), "nv")
    if (word.endsWith("s") && !word.endsWith("ss")) base(word.dropLast(1), "nv")
    for (suffix in listOf("ing", "ed", "est", "er")) {
        if (!word.endsWith(suffix)) continue
        val root = word.removeSuffix(suffix)
        val tag = if (suffix == "ing" || suffix == "ed") "v" else "a"
        if (root.length > 2 && root.last() == root[root.lastIndex - 1]) base(root.dropLast(1), tag)
        if (tag == "a" && root.endsWith('i')) base(root.dropLast(1) + "y", tag)
        base(root, tag)
        base(root + "e", tag)
    }
}

private val separators = Regex("[、。，,！？!?；;…]+")
private val latin = Regex("[a-z]+")
private val japaneseText = Regex("[ぁ-ゖ一-鿿ー]*[ぁ-ゖ][ぁ-ゖ一-鿿ー]*")

internal fun search(key: String, packs: List<PackedLexicon>): Results {
    fun lookup(word: String) = combine(word, packs.map { it.find(word) })
    val direct = lookup(key)
    if (direct.exact || key.isEmpty()) return direct
    val plain = key.replace(separators, "")
    if (plain.isNotEmpty() && plain != key) {
        val hit = lookup(plain)
        if (hit.exact) return hit
    }
    val isEnglish = latin.matches(plain)
    val forms = when {
        isEnglish -> english(plain)
        japaneseText.matches(plain) -> japanese(plain)
        else -> return direct
    }
    val matches = linkedMapOf<String, Sense>()
    val lemmas = mutableListOf<String>()
    for ((word, candidates) in forms.distinct().take(8).groupBy { it.word }) {
        val hit = lookup(word)
        if (!hit.exact) continue
        val confirmed = hit.senses.filter { sense ->
            if (isEnglish) {
                sense.id.startsWith("wn:") && candidates.any { sense.id.last() in it.tag } &&
                    sense.en.split(", ").any { normalize(it) == word }
            } else sense.id.startsWith("jm:") && sense.matchesJapanese(word) && candidates.any { it.tag in sense.label }
        }
        if (confirmed.isEmpty()) continue
        lemmas.add(word)
        val permitted = candidates.filter { candidate ->
            confirmed.any { s -> if (isEnglish) s.id.last() in candidate.tag else candidate.tag in s.label }
        }
        val usage = hit.senses.filter { s ->
            s.id.startsWith("expr:") && !isEnglish &&
                (normalize(s.ja) == word || normalize(s.kana) == word) &&
                permitted.any { candidate ->
                    val pos = if (candidate.tag == "keiyoushi") "日语形容词" else "日语动词"
                    pos in s.label
                }
        }
        val source = if (isEnglish) listOf("wze:", "wje:") else listOf("wzj:")
        val translations = hit.senses.filter { s ->
            source.any(s.id::startsWith) && !s.isReverse(word) && when {
                isEnglish -> normalize(s.en) == word && permitted.any {
                    ("v" in it.tag && " · 动" in s.label) || ("n" in it.tag && " · 名" in s.label) ||
                        ("a" in it.tag && " · 形" in s.label)
                }
                else -> permitted.any {
                    if (it.tag == "keiyoushi") " · 形" in s.label else " · 动" in s.label
                }
            }
        }
        for (s in usage + confirmed.filter { it.complete }.take(1) + translations + confirmed) matches[s.id] = s
    }
    return if (matches.isEmpty()) direct else Results(false, matches.values.toList(), lemmas)
}
