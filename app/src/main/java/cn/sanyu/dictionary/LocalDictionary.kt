package cn.sanyu.dictionary

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import java.io.Closeable
import java.io.File

/** All calls, including close, run on one worker. The APK is the source of truth. */
class LocalDictionary(private val context: Context) : Closeable {
    private var db: SQLiteDatabase? = null
    private val sql by lazy { context.assets.open("lookup.sql").bufferedReader().use { it.readText() } }

    @Suppress("DEPRECATION")
    private fun open(): SQLiteDatabase {
        val updated = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime
        val dir = File(context.noBackupFilesDir, "lexicon").apply { mkdirs() }
        val file = File(dir, "dictionary-$updated.db")
        if (!file.exists()) {
            val temp = File.createTempFile("install", ".tmp", dir)
            try {
                context.assets.open("dictionary.db").use { input ->
                    temp.outputStream().use { input.copyTo(it) }
                }
                check(temp.renameTo(file) || file.exists()) { "Could not install local dictionary" }
            } finally {
                temp.delete()
            }
        }
        val flags = SQLiteDatabase.OPEN_READONLY or SQLiteDatabase.NO_LOCALIZED_COLLATORS
        val opened = SQLiteDatabase.openDatabase(file.path, null, flags)
        dir.listFiles()?.filter { it != file && it.name.startsWith("dictionary-") && it.extension == "db" }
            ?.forEach { it.delete() }
        return opened
    }

    fun find(query: String): Results {
        val key = normalize(query)
        if (key.isEmpty()) return Results(false, emptyList())
        val database = db ?: open().also { db = it }
        val rows = mutableListOf<Pair<String, Sense>>()
        database.rawQuery(sql, arrayOf(key, key)).use { cursor ->
            while (cursor.moveToNext()) {
                rows += cursor.getString(0) to Sense(
                    cursor.getString(1), cursor.getString(2), cursor.getString(3),
                    cursor.getString(4), cursor.getString(5), cursor.getString(6),
                    cursor.getString(7), cursor.getString(8)
                )
            }
        }
        return selectResults(key, rows)
    }

    override fun close() {
        db?.close()
        db = null
    }
}
