package cn.sanyu.dictionary

import java.io.File

// A textual signal, not an expert judgement. Never award suggestions or the query field itself.
private fun containsTarget(senses: List<Sense>, language: String, anchors: List<String>): Boolean =
    senses.any { s ->
        val field = if (language == "zh") s.en else s.zh
        anchors.any { a ->
            if (language == "zh") Regex("(?i)(?<![a-z])" + Regex.escape(a) + "(?![a-z])").containsMatchIn(field)
            else a in field
        }
    }

fun main(args: Array<String>) {
    val baseline = "--v04" in args
    val version = if (baseline) "v04" else "v05"
    val dir = File(if (baseline) "build/v04" else "build/lexicon/assets")
    val files = listOf(File("app/src/main/assets/dictionary.syd")) +
        (if (baseline) emptyList() else listOf(File("app/src/main/assets/phrases.syd"))) +
        listOf("wordnet", "cedict", "jmdict").map { File(dir, "$it.syd") } +
        (if (baseline) emptyList() else listOf(File(dir, "wiktionary.syd")))
    val readers = files.map { PackedLexicon(it.inputStream().channel, 0, it.length(), 1024 * 1024 / files.size) }
    val japaneseTargets = File("data/eval/zh-ja.tsv").readLines().associate {
        it.substringBefore('\t') to it.substringAfter('\t')
    }
    check(japaneseTargets.size == 100)
    try {
        if (!baseline) {
            var probes = 0
            var top3 = 0
            for (line in File("data/phrases.tsv").readLines().drop(1)) {
                val cols = line.split('\t')
                val id = "expr:" + cols[0]
                val inputs = cols.slice(2..5) + cols.getOrNull(7).orEmpty().split('|')
                for (key in inputs.map(::normalize).filter { it.isNotEmpty() }.distinct()) {
                    val hit = search(key, readers)
                    check(hit.exact && hit.senses.any { it.id == id }) { "Missing $key -> $id" }
                    if (hit.senses.take(3).any { it.id == id }) top3++
                    probes++
                }
            }
            println("Expression spellings in top three: $top3/$probes")
        }
        for (lang in listOf("zh", "en", "ja")) {
            var found = 0
            var target = 0
            var forms = 0
            var bilingual = 0
            var wiki = 0
            var checked = 0
            var matched = 0
            val queries = File("data/eval/$lang.tsv").readLines()
            check(queries.size == 1000 && queries.map { normalize(it.substringBefore('\t')) }.distinct().size == 1000)
            val output = File("build/$version-$lang-review.tsv")
            output.printWriter().use { out ->
                out.println("query\ttarget\tmatch\ttop3_signal\ttop3_ids\treviewer1\treviewer2\tdecision\twiki_direction\tpair_signal")
                for (line in queries) {
                    val (term, anchors) = line.split('\t')
                    val key = normalize(term)
                    val hit = if (baseline) v04(key, readers.map { it.find(key) }) else search(key, readers)
                    val derived = hit.baseForms.isNotEmpty()
                    val eligible = hit.exact || derived
                    if (eligible) found++
                    if (derived) forms++
                    val top = if (eligible) hit.senses.take(3) else emptyList()
                    if (top.any { it.zh.isNotEmpty() && it.ja.isNotEmpty() }) bilingual++
                    // Only score entries carrying both languages. A Japanese headword matching
                    // a Chinese query is not itself a Japanese translation, and vice versa.
                    val prefix = when (lang) { "zh" -> "wjz:"; "ja" -> "wzj:"; else -> null }
                    val direct = prefix != null && top.any { it.id.startsWith(prefix) }
                    if (direct) wiki++
                    val alternate = if (lang == "ja") anchors else if (lang == "zh") japaneseTargets[term] else null
                    val pair = alternate?.let { cues ->
                        checked++
                        val match = top.any { s ->
                            val allowed = !s.id.startsWith("w") || s.id.startsWith("wn:") ||
                                (prefix != null && s.id.startsWith(prefix))
                            val field = if (lang == "zh") s.ja else s.zh
                            allowed && s.zh.isNotEmpty() && s.ja.isNotEmpty() && cues.split('|').any { it in field }
                        }
                        if (match) matched++
                        match
                    }
                    val signal = containsTarget(top, lang, anchors.split('|'))
                    if (signal) target++
                    val kind = if (derived) "derived" else if (hit.exact) "exact" else "miss"
                    val ids = top.joinToString(",") { it.id }
                    out.println("$term\t$anchors\t$kind\t$signal\t$ids\t\t\tpending\t$direct\t${pair ?: ""}")
                }
            }
            println("$lang found=$found derived=$forms top3_signal=$target zh_ja_top3=$bilingual / 1000 wiki=$wiki pair=$matched/$checked")
        }
    } finally {
        readers.forEach { it.close() }
    }
}

// v0.4 ranking frozen at 04b7d76. Use with the original packs only.
private fun v04(key: String, results: List<Results>): Results {
    val exact = results.any { it.exact }
    val latin = key.firstOrNull() in 'a'..'z'
    val ordered = results.filter { it.exact == exact }.flatMap { it.senses }.sortedBy {
        when {
            ':' !in it.id -> 0
            it.id.startsWith("cc:") || it.id.startsWith("jm:") -> if (latin) 2 else 1
            it.zh.isNotEmpty() && it.ja.isNotEmpty() -> 1
            it.zh.isNotEmpty() || it.ja.isNotEmpty() -> 2
            else -> 3
        }
    }
    return Results(exact, if (exact) ordered else ordered.take(5))
}
