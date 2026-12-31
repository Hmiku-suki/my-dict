package cn.sanyu.dictionary

import android.content.Context
import android.util.LruCache
import java.io.Closeable

/** One worker owns all APK slices and shares a 1 MiB decoded block budget across them. */
class LocalDictionary(private val context: Context) : Closeable {
    private val packs = mutableListOf<PackedLexicon>()
    private val recent = LruCache<String, Results>(32)

    fun prepare() {
        if (packs.isNotEmpty()) return
        val files = if (BuildConfig.FULL_LEXICON) {
            listOf("dictionary.syd", "phrases.syd", "wordnet.syd", "cedict.syd", "jmdict.syd", "wiktionary.syd")
        } else listOf("dictionary.syd", "phrases.syd")
        try {
            for (file in files) packs.add(DictionaryAsset.open(context, file, 1024 * 1024 / files.size))
        } catch (failure: Throwable) {
            close()
            throw failure
        }
    }

    fun find(query: String): Results {
        val key = normalize(query)
        if (key.isEmpty()) return Results(false, emptyList())
        recent.get(key)?.let { return it }
        prepare()
        val result = search(key, packs)
        if (result.senses.size <= 10) recent.put(key, result)
        return result
    }

    override fun close() {
        recent.evictAll()
        packs.forEach { it.close() }
        packs.clear()
    }
}
