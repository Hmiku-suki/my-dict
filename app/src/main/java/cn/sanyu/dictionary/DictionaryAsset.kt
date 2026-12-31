package cn.sanyu.dictionary

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import java.io.File
import java.math.BigInteger
import java.security.DigestInputStream
import java.security.MessageDigest

/** Runs on the lookup worker. Activity recreation can briefly leave two workers alive. */
internal object DictionaryAsset {
    @Synchronized
    fun open(context: Context): SQLiteDatabase {
        val dir = File(context.noBackupFilesDir, "lexicon")
        check(dir.isDirectory || dir.mkdirs()) { "Cannot create dictionary directory" }
        val digest = context.assets.open("dictionary.sha256").bufferedReader().use { it.readText().trim() }
        val file = File(dir, "dictionary-$digest.db")
        if (!file.exists()) install(context, file, digest)

        val flags = SQLiteDatabase.OPEN_READONLY or SQLiteDatabase.NO_LOCALIZED_COLLATORS
        val db = SQLiteDatabase.openDatabase(file.path, null, flags)
        // Retire previous copies (including v0.1 timestamp names) only after a successful open.
        dir.listFiles()?.forEach {
            if (it != file && it.name.startsWith("dictionary-") && it.extension == "db") it.delete()
        }
        return db
    }

    private fun install(context: Context, file: File, expected: String) {
        val temp = File.createTempFile("install", ".tmp", file.parentFile)
        try {
            val sha = MessageDigest.getInstance("SHA-256")
            DigestInputStream(context.assets.open("dictionary.db"), sha).use { input ->
                temp.outputStream().use { input.copyTo(it, 64 * 1024) }
            }
            val actual = BigInteger(1, sha.digest()).toString(16).padStart(64, '0')
            check(actual == expected) { "Dictionary content does not match its version" }
            check(temp.renameTo(file)) { "Cannot install local dictionary" }
        } finally {
            temp.delete()
        }
    }
}
