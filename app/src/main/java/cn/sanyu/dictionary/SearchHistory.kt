package cn.sanyu.dictionary

import android.content.Context
import org.json.JSONArray

/** Device-local search history and input-language preference. Never leaves the device. */
internal class SearchHistory(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun items(): List<String> {
        val raw = prefs.getString(KEY_ITEMS, null) ?: return emptyList()
        return runCatching {
            val array = JSONArray(raw)
            buildList(array.length()) {
                for (i in 0 until array.length()) {
                    val value = array.optString(i).trim()
                    if (value.isNotEmpty()) add(value)
                }
            }
        }.getOrDefault(emptyList())
    }

    fun record(term: String): List<String> {
        val cleaned = term.trim()
        if (cleaned.isEmpty() || cleaned.length > MAX_TERM_LENGTH) return items()
        val updated = buildList {
            add(cleaned)
            for (existing in items()) {
                if (existing != cleaned && size < MAX_ITEMS) add(existing)
            }
        }
        save(updated)
        return updated
    }

    fun remove(term: String): List<String> {
        val updated = items().filterNot { it == term }
        save(updated)
        return updated
    }

    fun clear() {
        prefs.edit().remove(KEY_ITEMS).apply()
    }

    fun inputLanguage(): InputLanguage {
        val saved = prefs.getString(KEY_INPUT_LANGUAGE, null) ?: return InputLanguage.AUTO
        return InputLanguage.entries.firstOrNull { it.name == saved } ?: InputLanguage.AUTO
    }

    fun setInputLanguage(language: InputLanguage) {
        prefs.edit().putString(KEY_INPUT_LANGUAGE, language.name).apply()
    }

    private fun save(items: List<String>) {
        val array = JSONArray()
        items.forEach { array.put(it) }
        prefs.edit().putString(KEY_ITEMS, array.toString()).apply()
    }

    companion object {
        private const val PREFS_NAME = "search_history"
        private const val KEY_ITEMS = "recent_queries"
        private const val KEY_INPUT_LANGUAGE = "input_language"
        internal const val MAX_ITEMS = 20
        private const val MAX_TERM_LENGTH = 120
    }
}
