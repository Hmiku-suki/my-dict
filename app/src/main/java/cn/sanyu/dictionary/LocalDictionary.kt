package cn.sanyu.dictionary

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.util.LruCache
import java.io.Closeable

/** One read-only connection and a short-lived cache, confined to the search worker. */
class LocalDictionary(private val context: Context) : Closeable {
    private var db: SQLiteDatabase? = null
    private val recent = LruCache<String, Results>(32)
    private val exact by lazy { sql("lookup.sql") }
    private val prefix by lazy { sql("prefix.sql") }

    private fun sql(asset: String) = context.assets.open(asset).bufferedReader().use { it.readText() }

    private fun connection() = db ?: DictionaryAsset.open(context).also { db = it }

    fun prepare() {
        connection()
    }

    fun find(query: String): Results {
        val key = normalize(query)
        if (key.isEmpty()) return Results(false, emptyList())
        recent.get(key)?.let { return it }

        val database = connection()
        val hits = database.read(exact, key)
        val result = if (hits.isNotEmpty()) {
            Results(true, hits)
        } else {
            Results(false, database.read(prefix, key))
        }
        if (result.senses.size <= 10) recent.put(key, result)
        return result
    }

    private fun SQLiteDatabase.read(sql: String, key: String): List<Sense> {
        val senses = ArrayList<Sense>()
        rawQuery(sql, arrayOf(key)).use { cursor ->
            while (cursor.moveToNext()) {
                senses.add(Sense(
                    cursor.getString(0), cursor.getString(1), cursor.getString(2), cursor.getString(3),
                    cursor.getString(4), cursor.getString(5), cursor.getString(6), cursor.getString(7)
                ))
            }
        }
        return senses
    }

    override fun close() {
        recent.evictAll()
        db?.close()
        db = null
    }
}
