package cn.sanyu.dictionary

// Keep all conversions on the lookup side. An alias must be checked against the
// original index and must never replace an exact match for a different language.
private val roman = buildMap {
    val vowels = "aiueo"
    fun row(prefix: String, symbols: String) {
        for ((i, kana) in symbols.withIndex()) {
            if (kana != '-') put(prefix + vowels[i], kana.toString())
        }
    }
    row("", "あいうえお")
    row("k", "かきくけこ")
    row("g", "がぎぐげご")
    row("s", "さしすせそ")
    row("z", "ざじずぜぞ")
    row("t", "たちつてと")
    row("d", "だぢづでど")
    row("n", "なにぬねの")
    row("h", "はひふへほ")
    row("b", "ばびぶべぼ")
    row("p", "ぱぴぷぺぽ")
    row("m", "まみむめも")
    row("y", "や-ゆ-よ")
    row("r", "らりるれろ")
    row("w", "わ---を")
    for ((i, prefix) in listOf("ky", "gy", "sy", "sh", "zy", "j", "jy", "ty", "ch",
            "cy", "dy", "ny", "hy", "by", "py", "my", "ry").withIndex()) {
        val kana = "きぎししじじじちちちぢにひびぴみり"[i].toString()
        put(prefix + 'a', kana + "ゃ")
        put(prefix + 'u', kana + "ゅ")
        put(prefix + 'o', kana + "ょ")
    }
    put("shi", "し")
    put("chi", "ち")
    put("tsu", "つ")
    put("fu", "ふ")
    put("ji", "じ")
    put("she", "しぇ")
    put("che", "ちぇ")
    put("je", "じぇ")
    for ((i, suffix) in "ぁぃぅぇぉ".withIndex()) {
        if (suffix != 'ぅ') {
            put("f" + vowels[i], "ふ" + suffix)
            put("v" + vowels[i], "ゔ" + suffix)
        }
    }
    put("vu", "ゔ")
}

private fun toKana(latin: String, katakanaLength: Boolean): String? {
    val result = StringBuilder()
    var index = 0
    while (index < latin.length) {
        val c = latin[index]
        val next = latin.getOrNull(index + 1)
        when {
            c == '-' -> result.append('ー')
            c == 'n' && (next == null || next !in "aiueoy") -> {
                result.append('ん')
                if (next == 'n' && index + 2 == latin.length) index++
            }
            c == 'm' && next != null && next in "bmp" -> result.append('ん')
            (c == next && c in "kgsztdhbpfr") || latin.startsWith("tch", index) -> result.append('っ')
            else -> {
                val length = (minOf(3, latin.length - index) downTo 1)
                    .firstOrNull { roman.containsKey(latin.substring(index, index + it)) } ?: return null
                result.append(roman.getValue(latin.substring(index, index + length)))
                index += length - 1
                if (latin.getOrNull(index + 1) == '~') {
                    result.append(if (katakanaLength) 'ー' else "あいうえう"["aiueo".indexOf(latin[index])])
                    index++
                }
            }
        }
        index++
    }
    return when (val kana = result.toString()) {
        "こんにちわ" -> "こんにちは"
        "こんばんわ" -> "こんばんは"
        else -> kana
    }
}

internal fun romanizedReadings(key: String, allowShort: Boolean = false): List<String> {
    val minLength = if (allowShort) 2 else 3
    if (key.length !in minLength..60 || key.first() == '-' || "--" in key) return emptyList()
    val latin = buildString {
        for (c in key) when (c) {
            in 'a'..'z', '-' -> append(c)
            'ā', 'â' -> append("a~")
            'ī', 'î' -> append("i~")
            'ū', 'û' -> append("u~")
            'ē', 'ê' -> append("e~")
            'ō', 'ô' -> append("o~")
            else -> return emptyList()
        }
    }
    val normal = toKana(latin, false) ?: return emptyList()
    return buildList {
        add(normal)
        if ('~' in latin) toKana(latin, true)?.let { if (it != normal) add(it) }
    }
}

// Each group is modern Japanese, traditional/older form, simplified Chinese.
// Only common unambiguous spelling correspondences are tried, never substring
// translation. Pairs with different meanings in Chinese stay script-specific.
private val scripts = """
    学學学 国國国 体體体 会會会 気氣气 読讀读 話話话 書書书 図圖图 館館馆
    車車车 駅驛驿 電電电 見見见 聞聞闻 買買买 帰歸归 発發发 変變变 広廣广
    強強强 教敎教 旧舊旧 台臺台 風風风 銀銀银 鉄鐵铁 価價价 圧壓压
    円圓圆 伝傳传 関關关 経經经 済濟济 産產产 芸藝艺 楽樂乐 数數数 様樣样
    実實实 対對对 応應应 歩步步 時時时 場場场 無無无 職職职 覚覺觉 号號号
    薬藥药 県縣县 区區区 帯帶带 質質质 網網网 頼賴赖 愛愛爱 語語语 訳譯译
    適適适 当當当 構構构 結結结 簡簡简 単單单 勧勸劝 進進进 東東东 雲雲云
    画畫画 漢漢汉 仏佛佛 竜龍龙 桜櫻樱 点點点 研硏研
    売賣卖 乗乘乘 長長长 絵繪绘 戦戰战 続續续 業業业 険險险
    試試试 験驗验 連連连 線線线 飯飯饭 魚魚鱼 極極极 費費费 雑雜杂 説說说
    違違违 夢夢梦 頭頭头 庁廳厅 鳥鳥鸟 離離离 競競竞 調調调 緑綠绿
    開開开 閉閉闭 門門门 渋澀涩 沢澤泽 辺邊边 顔顏颜 黒黑黑 麦麥麦
    復復复 許許许 写寫写 真眞真 歴歷历 録錄录 誌誌志 礼禮礼
    児兒儿 餅餠饼 昼晝昼 歓歡欢 動動动 難難难 斉齊齐 議議议 聴聽听
    総總总 報報报 恋戀恋 曽曾曾 敗敗败
""".trim().split(Regex("\\s+")).flatMap { group -> group.map { it to group } }.toMap()

internal fun alternateSpellings(
    key: String,
    language: InputLanguage = InputLanguage.AUTO
): List<String> {
    if (key.length !in 2..48 || !key.any { it in scripts || it == '舘' }) return emptyList()
    val variants = linkedSetOf<String>()
    val japanese = key.any { it in 'ぁ'..'ゖ' }
    val columns = when {
        japanese || language == InputLanguage.JA -> listOf(0)
        language == InputLanguage.ZH -> listOf(2, 1, 0)
        else -> listOf(0, 2, 1)
    }
    for (column in columns) {
        val form = buildString {
            for (c in key) append(scripts[if (c == '舘') '館' else c]?.get(column) ?: c)
        }
        if (form != key) variants.add(form)
    }
    return variants.toList()
}

// English spelling suggestions use one edit. Check a small set of likely edits
// before trying every inserted or substituted letter. Never return a mere pinyin
// match, prefix, or word that only occurs in the middle of a definition.
private fun edits(key: String, simple: Boolean): Set<String> = buildSet {
    for (i in key.indices) {
        val left = key.substring(0, i)
        val right = key.substring(i + 1)
        if (simple) {
            if (i > 0 && key[i] != key[i - 1]) add(left.dropLast(1) + key[i] + key[i - 1] + right)
            if (key.length == 3) continue
            add(left + right)
            add(left + key[i] + key[i] + right)
        } else {
            for (c in 'a'..'z') if (c != key[i]) {
                add(left + c + right)
                add(left + c + key[i] + right)
            }
        }
    }
    if (!simple) for (c in 'a'..'z') add(key + c)
}

internal fun spellingSuggestions(key: String, packs: List<PackedLexicon>): List<String> {
    if (key.length !in 3..22 || !key.all { it in 'a'..'z' }) return emptyList()
    val evidence = mutableMapOf<String, Int>()
    for (simple in listOf(true, false)) {
        if (!simple && (key.length == 3 || evidence.values.any { it >= 1000 })) break
        val variants = edits(key, simple)
        for (pack in packs) {
            for ((word, count) in pack.indexedEnglish(variants).entries.sortedByDescending { it.value }.take(5)) {
                val head = pack.exact(word, 3).senses.firstOrNull { candidate ->
                    val source = candidate.id.substringBefore(':', "core")
                    when (source) {
                        "wn" -> candidate.en.split(", ").any { it.lowercase() == word }
                        "core", "expr", "wze", "wje", "pick" -> candidate.en.lowercase() == word
                        else -> false
                    }
                } ?: continue
                val priority = when {
                    ':' !in head.id || head.id.startsWith("expr:") -> 1000
                    simple && word.length == key.length -> 100
                    else -> 0
                }
                evidence[word] = maxOf(evidence[word] ?: 0, priority + minOf(99, count))
            }
        }
    }
    return evidence.keys.sortedByDescending { evidence[it] }.take(3)
}
