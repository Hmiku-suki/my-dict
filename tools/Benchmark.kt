package cn.sanyu.dictionary

import java.io.File
import java.util.Locale

// Compile with the same PackedLexicon.kt, Lookup.kt and SenseGroups.kt as Android. No Android stubs needed.
private data class Query(val kind: String, val term: String, val ids: String)

fun main(args: Array<String>) {
    require(args.size >= 2) { "Expected queries.tsv and one or more .syd files" }
    val queries = File(args.first()).readLines().map { line ->
        val fields = line.split('\t')
        Query(fields[0], fields[1], fields[2])
    }
    require(queries.isNotEmpty())
    if (args.getOrNull(1) == "--combined") {
        val paths = args.drop(2)
        val readers = paths.map { path ->
            val file = File(path)
            PackedLexicon(file.inputStream().channel, 0, file.length(), 1024 * 1024 / paths.size)
        }
        try {
            measure(queries, true) { key -> combine(key, readers.map { it.find(key) }).also { it.meanings } }
        } finally {
            readers.forEach { it.close() }
        }
        return
    }
    for (path in args.drop(1)) {
        val file = File(path)
        val start = System.nanoTime()
        val pack = PackedLexicon(file.inputStream().channel, 0, file.length())
        val open = (System.nanoTime() - start) / 1e6
        println(String.format(Locale.ROOT, "%s %d B, open %.3f ms", file.name, file.length(), open))
        pack.use { measure(queries, false, pack::find) }
    }
}

private fun measure(queries: List<Query>, combined: Boolean, find: (String) -> Results) {
    val times = mutableMapOf<String, MutableList<Long>>()
    repeat(4) { round ->
        for (q in queries) {
            val before = System.nanoTime()
            val hit = find(normalize(q.term))
            val elapsed = System.nanoTime() - before
            val ids = hit.senses.map { it.id }
            val actual = if (combined) ids.sorted() else ids
            check(hit.exact == (combined || q.kind == "exact") && actual.joinToString(",") == q.ids) {
                "Different result for $q: $hit"
            }
            if (round > 0) times.getOrPut(q.kind) { ArrayList() }.add(elapsed)
        }
    }
    for ((kind, samples) in times) {
        samples.sort()
        val p50 = samples[(samples.size - 1) / 2] / 1000.0
        val p95 = samples[(samples.size - 1) * 95 / 100] / 1000.0
        println(String.format(Locale.ROOT, "%s %d lookups p50 %.1f us p95 %.1f us",
            kind, samples.size, p50, p95))
    }
}
