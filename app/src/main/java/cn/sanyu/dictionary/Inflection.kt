package cn.sanyu.dictionary

private data class Form(val word: String, val tag: String)
private val iRow = "いきぎしちにびみり"
private val aRow = "わかがさたなばまら"
private val endings = "うくぐすつぬぶむる"
private val eRow = "えけげせてねべめれ"
private val polite = listOf("ませんでした", "ました", "ません", "ましょう", "ます", "たいです", "たい", "たかった")
private val negative = listOf("なかったです", "なかった", "なくて", "ないです", "なければ", "ない")
private val adjectival = listOf("くありませんでした", "くありません", "くなかったです", "くなかった", "くないです",
    "かったです", "くない", "かったら", "かった", "くて", "ければ")
private val nominal = listOf("ではありませんでした", "じゃありませんでした", "ではありません", "じゃありません",
    "ではなかった", "じゃなかった", "ではない", "じゃない", "でした", "です")
private val teForms = listOf("ていませんでした", "ていました", "ています", "ていなかった", "ていない",
    "てください", "てしまいました", "てしまった", "てしまう", "ている", "ていた", "てる", "たり",
    "たら", "たことがある", "て", "た")

private fun japanese(word: String): List<Form> = buildList {
    fun base(text: String, tag: String) {
        if (text.length >= 2 && text != word) add(Form(text, tag))
    }
    fun voice(text: String) {
        // Remove causative and passive auxiliaries before recovering a verb stem.
        for (suffix in listOf("させられ", "され", "られ", "させ", "せられ", "れ", "せ")) {
            if (!text.endsWith(suffix)) continue
            val stem = text.removeSuffix(suffix)
            if (stem.isEmpty()) continue
            if (suffix == "させられ" || suffix == "られ" || suffix == "させ") {
                base(stem + "る", if (stem.endsWith("来")) "Kuru" else "Ichidan")
            }
            val index = aRow.indexOf(stem.last())
            if (index >= 0) base(stem.dropLast(1) + endings[index], "Godan")
            if (stem.endsWith("さ") || (stem.endsWith("させ") && suffix == "られ")) {
                val noun = if (stem.endsWith("さ")) stem.dropLast(1) else stem.dropLast(2)
                base(noun + "する", "suru")
                base(noun, "suru")
            }
        }
    }
    fun stem(text: String, row: String) {
        if (text.isEmpty()) return
        voice(text)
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
    nominal.firstOrNull(word::endsWith)?.let {
        base(word.removeSuffix(it), "keiyodoshi")
        base(word.removeSuffix(it), "keiyoushi")
    }
    if (word.endsWith("れば") && word.length >= 3) base(word.dropLast(2) + "る", "Ichidan")
    if (word.endsWith("ば") && word.length > 2) {
        val i = eRow.indexOf(word[word.length - 2])
        if (i >= 0) base(word.dropLast(2) + endings[i], "Godan")
    }
    if (word.endsWith("る")) voice(word.dropLast(1))
    polite.firstOrNull(word::endsWith)?.let { stem(word.removeSuffix(it), iRow) }
    negative.firstOrNull(word::endsWith)?.let { stem(word.removeSuffix(it), aRow) }
    val expanded = when {
        word.endsWith("ちゃった") -> word.dropLast(4) + "てしまった"
        word.endsWith("じゃった") -> word.dropLast(4) + "でしまった"
        else -> word
    }
    for (suffix in teForms) {
        val voiced = (if (suffix.first() == 'た') "だ" else "で") + suffix.drop(1)
        val isVoiced = expanded.endsWith(voiced)
        if (!isVoiced && !expanded.endsWith(suffix)) continue
        val text = expanded.dropLast(suffix.length)
        val root = text.dropLast(1)
        if (isVoiced) {
            if (text.endsWith("ん")) for (c in "むぶぬ") base(root + c, "Godan")
            if (text.endsWith("い")) base(root + "ぐ", "Godan")
        } else {
            voice(text)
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
        val eIndex = eRow.indexOf(word.last())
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

private fun lemmas(
    plain: String,
    lookup: (String) -> Results,
    language: InputLanguage = InputLanguage.AUTO
): Results? {
    val isEnglish = latin.matches(plain)
    val forms = when {
        isEnglish && (language == InputLanguage.AUTO || language == InputLanguage.EN) -> english(plain)
        japaneseText.matches(plain) && (language == InputLanguage.AUTO || language == InputLanguage.JA) -> japanese(plain)
        else -> return null
    }
    val matches = mutableListOf<Pair<String, List<Sense>>>()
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
        val permitted = candidates.filter { candidate ->
            confirmed.any { s -> if (isEnglish) s.id.last() in candidate.tag else candidate.tag in s.label }
        }
        val usage = hit.senses.filter { s ->
            s.id.startsWith("expr:") && !isEnglish &&
                (normalize(s.ja) == word || normalize(s.kana) == word) &&
                permitted.any { candidate ->
                    val pos = if (candidate.tag.startsWith("keiyo")) "日语形容词" else "日语动词"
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
                    if (it.tag.startsWith("keiyo")) " · 形" in s.label else " · 动" in s.label
                }
            }
        }
        matches.add(word to (usage + confirmed.filter { it.rankedComplete }.take(1) + translations + confirmed))
    }
    if (matches.isEmpty()) return null
    // 遊んで can also suggest 遊む, an uncommon spelling of 荒む. Prefer a
    // primary spelling (遊ぶ) over an alternate when both pass the POS check.
    if (!isEnglish && matches.size > 1) matches.sortBy { (word, candidates) ->
        if (word.any { it in '一'..'鿿' } && candidates.none { it.id.startsWith("jm:") &&
                it.japaneseHead == word }) 1 else 0
    }
    return Results(false, matches.flatMap { it.second }.distinctBy { it.id }, matches.map { it.first })
}

private val Results.onlyNames: Boolean
    get() = exact && senses.isNotEmpty() && senses.all { it.id.startsWith("wd:") }

internal fun search(
    key: String,
    packs: List<PackedLexicon>,
    language: InputLanguage = InputLanguage.AUTO
): Results {
    fun lookup(word: String) = combine(word, packs.map { it.exact(word) }, language)
    val direct = combine(key, packs.map { it.find(key) }, language)
    if (key.isEmpty()) return direct
    val plain = key.replace(separators, "")
    // When Japanese mode is selected explicitly, prioritize romaji-to-kana resolution
    // so short/colliding romaji like "pan", "ran", "ai", "suki" are not shadowed by English or pinyin.
    if (language == InputLanguage.JA && plain.isNotEmpty()) {
        val readings = romanizedReadings(plain, allowShort = true)
        if (readings.isNotEmpty()) {
            for (kana in readings) {
                val hit = lookup(kana)
                if (hit.exact && !hit.onlyNames) {
                    return hit.copy(exact = false, matchedForm = kana)
                }
            }
            for (kana in readings) {
                lemmas(kana, ::lookup, language)?.let { return it.copy(matchedForm = kana) }
            }
        }
    }
    // A film called "Flights" must not suppress the plural of "flight".
    // Preserve normal word and reading resolution, then append the exact name as a separate card.
    val initial = if (plain == key || plain.isEmpty() || direct.exact && !direct.onlyNames) direct else lookup(plain)
    val name = when {
        direct.onlyNames -> direct
        initial.onlyNames -> initial
        else -> null
    }
    fun withName(hit: Results) = if (name == null) hit else hit.copy(senses = hit.senses + name.senses)
    val allowEnglishSuggestions = language == InputLanguage.AUTO || language == InputLanguage.EN
    if (initial.exact && !initial.onlyNames) {
        if (initial.senses.all { it.ja.endsWith("の誤記。") || "拼寫錯誤" in it.zh }) {
            val suggestions = if (allowEnglishSuggestions) spellingSuggestions(plain, packs) else emptyList()
            return withName(initial.copy(suggestions = suggestions))
        }
        // Some romanizations also have an English or pinyin entry, e.g. suki.
        // Offer a separate kana lookup; do not mix it with the literal results.
        if (language == InputLanguage.AUTO && plain.length >= 4 && initial.senses.size <= 4) {
            for (kana in romanizedReadings(plain)) {
                if (initial.senses.any { it.matchesJapanese(kana) || normalize(it.kana) == kana }) break
                val hit = lookup(kana)
                if (hit.exact && !hit.onlyNames && hit.senses.any { it.complete && (it.matchesJapanese(kana) || normalize(it.kana) == kana) }) {
                    return withName(initial.copy(suggestions = listOf(kana)))
                }
            }
        }
        return withName(initial)
    }
    if (plain.isEmpty()) return direct
    lemmas(plain, ::lookup, language)?.let { return withName(it) }
    val readings = if (language == InputLanguage.AUTO || language == InputLanguage.JA) {
        romanizedReadings(plain, allowShort = language == InputLanguage.JA)
    } else emptyList()
    val alternatives = if (readings.isNotEmpty()) readings else alternateSpellings(plain, language)
    for (word in alternatives) {
        val hit = lookup(word)
        if (hit.exact && !hit.onlyNames) return withName(hit.copy(exact = false, matchedForm = word))
    }
    for (word in alternatives) {
        if (word.any { it in 'ぁ'..'ゖ' }) {
            lemmas(word, ::lookup, language)?.let { return withName(it.copy(matchedForm = word)) }
        }
    }
    if (name != null) return name
    // Prefixes stay stable while typing. Never silently change an input to the
    // closest English spelling. A tap starts a separate exact lookup instead.
    if (direct.senses.isNotEmpty()) {
        if (!allowEnglishSuggestions || plain.length < 3 || direct.senses.any {
                (':' !in it.id || it.id.startsWith("expr:")) && normalize(it.en).startsWith(plain)
            }) return direct
        return direct.copy(suggestions = spellingSuggestions(plain, packs).filterNot { it.startsWith(plain) }.take(1))
    }
    val suggestions = if (allowEnglishSuggestions) spellingSuggestions(plain, packs) else emptyList()
    return direct.copy(suggestions = suggestions)
}
