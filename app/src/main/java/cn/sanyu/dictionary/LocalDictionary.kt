package cn.sanyu.dictionary

import android.content.Context
import android.util.LruCache
import java.io.Closeable

/** The search worker owns one APK descriptor and a small cache of normalized queries. */
class LocalDictionary(private val context: Context) : Closeable {
    private var pack: PackedLexicon? = null
    private val recent = LruCache<String, Results>(32)

    private fun reader() = pack ?: DictionaryAsset.open(context).also { pack = it }

    fun prepare() {
        reader()
    }

    fun find(query: String): Results {
        val key = normalize(query)
        if (key.isEmpty()) return Results(false, emptyList())
        recent.get(key)?.let { return it }
        val result = reader().find(key)
        if (result.senses.size <= 10) recent.put(key, result)
        return result
    }

    override fun close() {
        recent.evictAll()
        pack?.close()
        pack = null
    }
}
