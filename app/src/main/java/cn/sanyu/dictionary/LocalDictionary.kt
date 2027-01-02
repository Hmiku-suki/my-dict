package cn.sanyu.dictionary

import android.content.Context
import java.io.Closeable

/** One worker owns all APK slices and shares a 1 MiB decoded block budget across them. */
class LocalDictionary(private val context: Context) : Closeable {
    private val packs = mutableListOf<PackedLexicon>()
    private val cache = ResultCache()

    fun prepare() {
        if (packs.isNotEmpty()) return
        val files = if (BuildConfig.FULL_LEXICON) {
            listOf("trilingual.syd")
        } else listOf("dictionary.syd", "phrases.syd")
        try {
            for (file in files) packs.add(DictionaryAsset.open(context, file, 1024 * 1024 / files.size))
        } catch (failure: Throwable) {
            close()
            throw failure
        }
    }

    fun find(query: String, language: InputLanguage = InputLanguage.AUTO): Results {
        val key = normalize(query)
        if (key.isEmpty()) return Results(false, emptyList())
        val cacheKey = if (language == InputLanguage.AUTO) key else "${language.name}:$key"
        cache[cacheKey]?.let { return it }
        prepare()
        val result = search(key, packs, language)
        cache.recordMiss(cacheKey, result)
        return result
    }

    override fun close() {
        cache.clear()
        packs.forEach { it.close() }
        packs.clear()
    }
}
