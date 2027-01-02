package cn.sanyu.dictionary

import java.io.File

// Output the cards shown by the Android preview. A suggestion does not answer a query.
object SearchCoverage {
    @JvmStatic fun main(args: Array<String>) {
        require(args.size == 3) { "Expected pack.syd, query TSV and result TSV" }
        val file = File(args[0])
        val comparisons = File("app/src/main/res/values/contrasts.xml").readLines()
            .filter { it.trim().startsWith("<item>") }
            .flatMap { line ->
                val words = line.substringAfter("<item>").split('|')
                listOf(normalize(words[0]), normalize(words[4]))
            }.toSet()
        val pack = PackedLexicon(file.inputStream().channel, 0, file.length(), 1024 * 1024, 64)
        val readers = listOf(pack)
        pack.use {
            File(args[2]).printWriter(Charsets.UTF_8).use { out ->
                out.println("set\tquery\tmatch\tids\tcomplete\tmissing")
                File(args[1]).forEachLine { row ->
                    val (set, text) = row.split('\t')
                    val key = normalize(text)
                    val result = search(key, readers)
                    val word = result.baseForms.singleOrNull() ?: result.matchedForm ?: key
                    val pair = result.exact && word in comparisons
                    val match = when {
                        pair -> "comparison"
                        result.exact -> "exact"
                        result.resolved -> "derived"
                        else -> "miss"
                    }
                    val top = if (result.resolved && !pair) result.meanings.summary(word) else emptyList()
                    val missing = if (pair) "" else buildString {
                        if (top.none { it.zh.isNotEmpty() }) append("z")
                        if (top.none { it.en.isNotEmpty() }) append("e")
                        if (top.none { it.ja.isNotEmpty() }) append("j")
                    }
                    out.println(listOf(set, text, match, top.joinToString(",") { it.id },
                        pair || top.any { it.complete }, missing).joinToString("\t"))
                }
            }
        }
    }
}
