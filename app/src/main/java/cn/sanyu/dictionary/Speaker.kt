package cn.sanyu.dictionary

import android.content.Context
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.widget.Toast
import java.io.Closeable
import java.util.Locale

private val bracketedNote = Regex("[（(【\\[「][^）)】\\]」]*[）)】\\]」]")

/** Extract a clean, single headword or phrase suitable for offline speech synthesis. */
internal fun speakableText(language: Language, word: String): String {
    val primary = when (language) {
        Language.ZH -> word.substringBefore('／').substringBefore('；').substringBefore(';')
        Language.JA -> word.substringBefore('；').substringBefore('【').substringBefore('、')
        Language.EN -> word.substringBefore(';').substringBefore(" / ")
    }
    val cleaned = bracketedNote.replace(primary, "")
        .replace(Regex("\\s+"), " ")
        .trim()
        .trim('、', '，', ',', '。', '.')
    val fallback = if (cleaned.isEmpty()) primary.trim() else cleaned
    return if (fallback.length > 100) fallback.substring(0, 100).trim() else fallback
}

/** Lazy offline-only wrapper over the platform TextToSpeech engine. */
internal class Speaker(private val context: Context) : Closeable {
    private var engine: TextToSpeech? = null
    private var ready = false
    private var failed = false
    private var pending: Pair<Language, String>? = null
    private var closed = false

    fun speak(language: Language, word: String) {
        if (closed) return
        val text = speakableText(language, word)
        if (text.isEmpty()) return
        if (failed) {
            Toast.makeText(context, R.string.tts_unavailable, Toast.LENGTH_SHORT).show()
            return
        }
        val tts = engine
        if (tts == null) {
            pending = language to text
            engine = TextToSpeech(context.applicationContext) { status ->
                if (closed) return@TextToSpeech
                if (status == TextToSpeech.SUCCESS) {
                    ready = true
                    val queued = pending
                    pending = null
                    if (queued != null) speakNow(queued.first, queued.second)
                } else {
                    failed = true
                    pending = null
                    Toast.makeText(context, R.string.tts_unavailable, Toast.LENGTH_SHORT).show()
                }
            }
            return
        }
        if (!ready) {
            pending = language to text
            return
        }
        speakNow(language, text)
    }

    private fun speakNow(language: Language, text: String) {
        val tts = engine ?: return
        val locale = when (language) {
            Language.ZH -> Locale.SIMPLIFIED_CHINESE
            Language.JA -> Locale.JAPANESE
            Language.EN -> Locale.US
        }
        val voice = runCatching {
            tts.voices?.firstOrNull { candidate ->
                !candidate.isNetworkConnectionRequired &&
                    candidate.locale.language == locale.language &&
                    (locale.country.isEmpty() || candidate.locale.country == locale.country)
            } ?: tts.voices?.firstOrNull { candidate ->
                !candidate.isNetworkConnectionRequired && candidate.locale.language == locale.language
            }
        }.getOrNull()
        val availability = if (voice != null) {
            tts.voice = voice
            TextToSpeech.LANG_AVAILABLE
        } else {
            val direct = tts.setLanguage(locale)
            if (direct == TextToSpeech.LANG_MISSING_DATA || direct == TextToSpeech.LANG_NOT_SUPPORTED) {
                if (language == Language.EN) tts.setLanguage(Locale.ENGLISH) else direct
            } else direct
        }
        if (availability == TextToSpeech.LANG_MISSING_DATA || availability == TextToSpeech.LANG_NOT_SUPPORTED) {
            Toast.makeText(context, R.string.tts_missing_voice, Toast.LENGTH_SHORT).show()
            return
        }
        @Suppress("DEPRECATION")
        val params = Bundle().apply {
            putString(TextToSpeech.Engine.KEY_FEATURE_NETWORK_SYNTHESIS, "false")
        }
        tts.stop()
        tts.speak(text, TextToSpeech.QUEUE_FLUSH, params, "sanyu_${language.name}")
    }

    override fun close() {
        closed = true
        pending = null
        ready = false
        engine?.let {
            runCatching { it.stop() }
            runCatching { it.shutdown() }
        }
        engine = null
    }
}
