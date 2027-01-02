package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.Layout
import android.text.SpannableStringBuilder
import android.text.TextUtils
import android.text.TextWatcher
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import kotlin.math.roundToInt

internal fun extractIncomingQuery(intent: Intent?): String? {
    if (intent == null) return null
    val raw = when (intent.action) {
        Intent.ACTION_PROCESS_TEXT -> intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT)
        Intent.ACTION_SEND -> if (intent.type?.startsWith("text/") == true) {
            intent.getCharSequenceExtra(Intent.EXTRA_TEXT)
        } else null
        else -> null
    } ?: return null
    val cleaned = raw.toString().replace(Regex("\\s+"), " ").trim()
    if (cleaned.isEmpty()) return null
    return if (cleaned.length > 120) cleaned.substring(0, 120).trim() else cleaned
}

class MainActivity : Activity() {
    private lateinit var searches: SearchController
    private lateinit var history: SearchHistory
    private lateinit var speaker: Speaker
    private lateinit var inputLanguageButton: TextView
    private lateinit var query: EditText
    private lateinit var clear: View
    private lateinit var content: LinearLayout
    private lateinit var scroll: ScrollView
    private val contrasts by lazy { resources.comparisons() }
    private val mainHandler = Handler(Looper.getMainLooper())
    private var pendingHistoryTask: Runnable? = null
    private var nextSearchImmediate = false
    private var inputLanguage = InputLanguage.AUTO
    private var detailed = false
    private val ink get() = getColor(R.color.ink)
    private val muted get() = getColor(R.color.muted)
    private val green get() = getColor(R.color.accent)
    private val wikiSources = setOf("wzz", "wjj", "wzj", "wjz", "wje", "wze", "wtz", "wtj")
    private val rule get() = getColor(R.color.rule)
    private val Int.dp get() = (this * resources.displayMetrics.density).roundToInt()

    override fun attachBaseContext(base: Context) {
        super.attachBaseContext(base)
        base.nightOverride()?.let { applyOverrideConfiguration(it) }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        setContentView(R.layout.activity_main)
        applySystemInsets(findViewById(R.id.root))
        setupAppearance()
        history = SearchHistory(applicationContext)
        speaker = Speaker(this)
        inputLanguage = state?.getString(STATE_INPUT_LANGUAGE)
            ?.let { saved -> InputLanguage.entries.firstOrNull { it.name == saved } }
            ?: history.inputLanguage()
        inputLanguageButton = findViewById(R.id.input_language)
        query = findViewById(R.id.query)
        clear = findViewById(R.id.clear)
        content = findViewById(R.id.content)
        scroll = findViewById(R.id.scroll)
        updateInputLanguageUi()
        inputLanguageButton.setOnClickListener { showInputLanguageDialog() }
        searches = SearchController(applicationContext) { term, _, outcome ->
            if (!isFinishing && !isDestroyed) {
                outcome.onSuccess { results ->
                    scroll.scrollTo(0, 0)
                    showResults(results)
                    if (results.resolved) scheduleHistoryRecord(term)
                }.onFailure {
                    Log.e("LocalDictionary", "Local lookup failed", it)
                    content.removeAllViews()
                    heading(getString(R.string.lookup_failed))
                    message(getString(R.string.lookup_failed_hint))
                }
            }
        }
        findViewById<View>(R.id.sources).setOnClickListener { showSources() }
        clear.setOnClickListener {
            query.text.clear()
            query.requestFocus()
            getSystemService(InputMethodManager::class.java).showSoftInput(query, 0)
        }
        query.setOnEditorActionListener { _, action, _ ->
            if (action != EditorInfo.IME_ACTION_SEARCH) return@setOnEditorActionListener false
            val text = query.text.toString().trim()
            if (text.isNotEmpty()) {
                cancelPendingHistory()
                history.record(text)
                searches.submit(text, inputLanguage, immediate = true)
            }
            hideKeyboard()
            true
        }
        query.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                val immediate = nextSearchImmediate
                nextSearchImmediate = false
                refresh(immediate = immediate)
            }
        })
        val incoming = if (state == null) extractIncomingQuery(intent) else null
        if (incoming != null) {
            applyQuery(incoming, recordNow = true)
        } else {
            refresh(immediate = true)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        extractIncomingQuery(intent)?.let { applyQuery(it, recordNow = true) }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_DETAILED, detailed)
        outState.putString(STATE_INPUT_LANGUAGE, inputLanguage.name)
    }

    override fun onRestoreInstanceState(state: Bundle) {
        super.onRestoreInstanceState(state)
        // Restoring the EditText triggers refresh before its asynchronous lookup returns.
        detailed = state.getBoolean(STATE_DETAILED)
    }

    private fun languageTitle(language: Language): String = when (language) {
        Language.ZH -> getString(R.string.lang_zh)
        Language.JA -> getString(R.string.lang_ja)
        Language.EN -> getString(R.string.lang_en)
    }

    private fun updateInputLanguageUi() {
        inputLanguageButton.text = getString(
            when (inputLanguage) {
                InputLanguage.AUTO -> R.string.input_lang_auto_short
                InputLanguage.ZH -> R.string.input_lang_zh_short
                InputLanguage.JA -> R.string.input_lang_ja_short
                InputLanguage.EN -> R.string.input_lang_en_short
            }
        )
        query.hint = getString(
            when (inputLanguage) {
                InputLanguage.AUTO -> R.string.search_hint
                InputLanguage.ZH -> R.string.search_hint_zh
                InputLanguage.JA -> R.string.search_hint_ja
                InputLanguage.EN -> R.string.search_hint_en
            }
        )
    }

    private fun showInputLanguageDialog() {
        val checked = InputLanguage.entries.indexOf(inputLanguage).coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.input_lang_title)
            .setSingleChoiceItems(R.array.input_lang_choices, checked) { dialog, index ->
                dialog.dismiss()
                val chosen = InputLanguage.entries.getOrNull(index) ?: return@setSingleChoiceItems
                if (chosen != inputLanguage) {
                    inputLanguage = chosen
                    history.setInputLanguage(chosen)
                    updateInputLanguageUi()
                    if (query.text.isNotBlank()) refresh(immediate = true)
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun applyQuery(term: String, recordNow: Boolean = false) {
        cancelPendingHistory()
        if (recordNow) history.record(term)
        nextSearchImmediate = true
        query.setText(term)
        query.setSelection(query.text.length)
        hideKeyboard()
    }

    private fun cancelPendingHistory() {
        pendingHistoryTask?.let(mainHandler::removeCallbacks)
        pendingHistoryTask = null
    }

    private fun scheduleHistoryRecord(term: String) {
        cancelPendingHistory()
        val cleaned = term.trim()
        if (cleaned.isEmpty()) return
        val task = Runnable {
            if (!isFinishing && !isDestroyed && query.text.toString().trim() == cleaned) {
                history.record(cleaned)
            }
        }
        pendingHistoryTask = task
        mainHandler.postDelayed(task, HISTORY_COMMIT_MS)
    }

    private fun refresh(immediate: Boolean = false) {
        detailed = false
        cancelPendingHistory()
        val text = query.text.toString()
        clear.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE
        if (text.isBlank()) {
            searches.submit("", inputLanguage, immediate = true)
            content.removeAllViews()
            scroll.scrollTo(0, 0)
            showHome()
            return
        }
        // Keep the current content visible until asynchronous lookup finishes to avoid flicker.
        searches.submit(text, inputLanguage, immediate = immediate)
    }

    private fun hideKeyboard() {
        getSystemService(InputMethodManager::class.java).hideSoftInputFromWindow(query.windowToken, 0)
        query.clearFocus()
    }

    private fun label(text: CharSequence, size: Int, color: Int, bold: Boolean = false) =
        TextView(this).apply {
            this.text = text
            textSize = size.toFloat()
            setTextColor(color)
            breakStrategy = Layout.BREAK_STRATEGY_BALANCED
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    private fun row() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }

    private fun borderlessRipple(): Int {
        val out = TypedValue()
        theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, out, true)
        return out.resourceId
    }

    private fun speakButton(language: Language, word: String): ImageButton =
        ImageButton(this).apply {
            setImageResource(R.drawable.ic_speak)
            setBackgroundResource(borderlessRipple())
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            contentDescription = getString(R.string.speak_desc, languageTitle(language))
            setOnClickListener { speaker.speak(language, word) }
        }

    private fun card(): LinearLayout {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                setColor(getColor(R.color.surface))
                setStroke(1.dp, rule)
                cornerRadius = 18.dp.toFloat()
            }
            setPadding(17.dp, 8.dp, 17.dp, 8.dp)
        }
        content.addView(box, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
            bottomMargin = 12.dp
        })
        return box
    }

    private fun LinearLayout.divider() = addView(View(context).apply {
        setBackgroundColor(rule)
    }, MATCH_PARENT, 1.dp)

    private fun showHome() {
        showHistory()
        showExamples()
    }

    private fun showHistory() {
        val recent = history.items()
        if (recent.isEmpty()) return
        content.addView(row().apply {
            setPadding(2.dp, 6.dp, 0, 2.dp)
            addView(label(getString(R.string.recent_searches), 14, muted),
                LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            addView(label(getString(R.string.clear_history), 14, green, true).apply {
                minimumHeight = 48.dp
                minWidth = 48.dp
                gravity = Gravity.CENTER
                setPadding(8.dp, 0, 8.dp, 0)
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener {
                    AlertDialog.Builder(this@MainActivity)
                        .setMessage(R.string.clear_history_confirm)
                        .setPositiveButton(R.string.clear_history_action) { _, _ ->
                            history.clear()
                            if (query.text.isBlank()) {
                                content.removeAllViews()
                                showHome()
                            }
                        }
                        .setNegativeButton(android.R.string.cancel, null)
                        .show()
                }
            })
        })
        val box = card()
        recent.take(MAX_VISIBLE_HISTORY).forEachIndexed { index, term ->
            if (index > 0) box.divider()
            box.addView(row().apply {
                minimumHeight = 52.dp
                addView(label(term, 17, ink).apply {
                    maxLines = 1
                    ellipsize = TextUtils.TruncateAt.END
                    minimumHeight = 48.dp
                    gravity = Gravity.CENTER_VERTICAL
                    setBackgroundResource(android.R.drawable.list_selector_background)
                    setOnClickListener { applyQuery(term, recordNow = true) }
                }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(ImageButton(this@MainActivity).apply {
                    setImageResource(R.drawable.ic_clear)
                    setBackgroundResource(borderlessRipple())
                    scaleType = ImageView.ScaleType.CENTER_INSIDE
                    contentDescription = getString(R.string.remove_history_item, term)
                    setOnClickListener {
                        history.remove(term)
                        if (query.text.isBlank()) {
                            content.removeAllViews()
                            showHome()
                        }
                    }
                }, LinearLayout.LayoutParams(44.dp, 44.dp))
            })
        }
    }

    private fun showExamples() {
        content.addView(label(getString(R.string.try_these), 14, muted).apply {
            setPadding(2.dp, 15.dp, 0, 14.dp)
        })
        val box = card()
        listOf(
            "手紙" to getString(R.string.example_tegami_hint),
            "bank" to getString(R.string.example_bank_hint),
            "猫の手も借りたい" to getString(R.string.example_cat_hint),
            "塞翁失马" to getString(R.string.example_saiweng_hint),
            "break the ice" to getString(R.string.example_ice_hint)
        ).forEachIndexed { index, (word, hint) ->
            if (index > 0) box.divider()
            box.addView(row().apply {
                minimumHeight = 62.dp
                addView(label(word, 19, ink), LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(label(hint, 14, muted))
                addView(label("  ›", 22, green))
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener { applyQuery(word, recordNow = true) }
            })
        }
        message(getString(if (BuildConfig.FULL_LEXICON) R.string.footer_full else R.string.footer_sample))
    }

    private fun message(text: String) {
        content.addView(label(text, 14, muted).apply {
            setLineSpacing(4.dp.toFloat(), 1f)
            setPadding(2.dp, 6.dp, 2.dp, 0)
        })
    }

    private fun heading(title: String) = heading(label(title, 14, muted))

    private fun heading(leading: View, gap: Language? = null) {
        content.addView(row().apply {
            leading.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            addView(leading, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            val action = if (gap == null) getString(R.string.online)
                else getString(R.string.lookup_missing, languageTitle(gap))
            addView(label(action, 14, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER_VERTICAL
                contentDescription = if (gap == null) getString(R.string.online_desc)
                    else getString(R.string.lookup_missing_desc, languageTitle(gap))
                setOnClickListener { openOnline(gap) }
            })
        })
    }

    internal fun showResults(results: Results) {
        content.removeAllViews()
        if (results.senses.isEmpty()) {
            if (results.suggestions.isNotEmpty()) {
                heading(getString(R.string.did_you_mean))
                spellingChoices(results.suggestions)
            } else {
                heading(getString(R.string.not_found))
                message(getString(R.string.not_found_hint))
            }
            return
        }
        if (!results.resolved) {
            heading(getString(R.string.prefix_matches))
            spellingChoices(results.suggestions, getString(R.string.try_word))
            appendCards(results.meanings, 0)
            return
        }
        val gap = Language.entries.firstOrNull { language ->
            results.senses.none { it.word(language).isNotBlank() }
        }
        heading(viewTabs(results), gap)
        val kana = results.suggestions.firstOrNull()?.any { it in 'ぁ'..'ゖ' } == true
        spellingChoices(
            results.suggestions,
            getString(if (kana) R.string.try_japanese_reading else R.string.try_word)
        )
        renderMeanings(results)
    }

    private fun spellingChoices(terms: List<String>, hint: String = "") {
        for (term in terms) {
            val prompt = if (hint.isEmpty()) term else "$hint · $term"
            content.addView(label("$prompt   ›", 16, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER_VERTICAL
                contentDescription = getString(R.string.query_term_desc, term)
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener { applyQuery(term, recordNow = true) }
            })
        }
    }

    private fun viewTabs(results: Results): View {
        val count = results.meanings.size
        return row().apply {
            fun tab(title: String, all: Boolean) {
                val active = detailed == all
                addView(label(title, 15, if (active) green else muted, active).apply {
                    isSelected = active
                    gravity = Gravity.CENTER
                    minimumHeight = 48.dp
                    minimumWidth = 52.dp
                    setPadding(8.dp, 0, 8.dp, 0)
                    if (active) {
                        setCompoundDrawablesWithIntrinsicBounds(null, null, null, GradientDrawable().apply {
                            setColor(green)
                            setSize(24.dp, 2.dp)
                        })
                        compoundDrawablePadding = 4.dp
                        setPadding(8.dp, 6.dp, 8.dp, 0)
                    } else {
                        setBackgroundResource(android.R.drawable.list_selector_background)
                        setOnClickListener {
                            detailed = all
                            scroll.scrollTo(0, 0)
                            showResults(results)
                        }
                    }
                })
            }
            tab(getString(R.string.tab_quick), false)
            tab(getString(R.string.tab_all, count), true)
        }
    }

    private fun renderMeanings(results: Results) {
        val typed = normalize(query.text.toString())
        val notes = buildList {
            results.matchedForm?.let {
                val method = getString(
                    if (typed.any { c -> c in '一'..'鿿' }) R.string.alt_spelling else R.string.romaji_form
                )
                add("$method · $it")
            }
            if (results.baseForms.isNotEmpty()) {
                val joined = results.baseForms.joinToString(getString(R.string.list_separator))
                add(getString(R.string.possible_base_forms, joined))
            }
        }
        if (notes.isNotEmpty()) {
            content.addView(label(notes.joinToString("   "), 14, muted)
                .apply { setPadding(2.dp, 0, 0, 10.dp) })
        }
        if (detailed) {
            appendCards(results.meanings, 0)
            return
        }
        val key = results.baseForms.singleOrNull() ?: results.matchedForm ?: typed
        val pair = if (results.exact && inputLanguage != InputLanguage.EN) contrasts[key] else null
        if (pair != null) compareLanguages(pair) else summarize(key, results.meanings.summary(key))
    }

    private fun compareLanguages(pair: List<Usage>) {
        val ordered = when (inputLanguage) {
            InputLanguage.ZH -> pair.sortedBy { if (it.language == "中文") 0 else 1 }
            InputLanguage.JA -> pair.sortedBy { if (it.language == "日语") 0 else 1 }
            else -> pair
        }
        val box = card()
        ordered.forEachIndexed { index, usage ->
            if (index > 0) box.divider()
            val lang = if (usage.language == "日语") Language.JA else Language.ZH
            box.addView(row().apply {
                setPadding(0, 12.dp, 0, 0)
                val japanese = lang == Language.JA
                val tint = getColor(if (japanese) R.color.japanese else R.color.accent)
                addView(label(languageTitle(lang), 14, tint, true).apply {
                    setPadding(9.dp, 4.dp, 9.dp, 4.dp)
                    background = GradientDrawable().apply {
                        setColor(getColor(if (japanese) R.color.japanese_bg else R.color.chinese_bg))
                        cornerRadius = 7.dp.toFloat()
                    }
                })
                addView(label(usage.word + "   " + usage.reading, 16, muted).apply {
                    setPadding(12.dp, 0, 0, 0)
                    setTextIsSelectable(true)
                }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(speakButton(lang, usage.word), LinearLayout.LayoutParams(44.dp, 44.dp))
            })
            box.addView(label(usage.meaning, 23, ink, true).apply {
                setPadding(0, 10.dp, 0, 5.dp)
                setTextIsSelectable(true)
            })
            box.translation(Language.EN, usage.english, "", 16)
            box.addView(label(usage.example, 16, muted).apply {
                setPadding(0, 0, 0, 16.dp)
                setTextIsSelectable(true)
            })
        }
    }

    private fun summarize(key: String, senses: List<Sense>) {
        val authored = senses.filter { it.authored }
        val shared = authored.sharedHead(key)
        val first = senses.firstOrNull() ?: return
        // Japanese readings and romaji often lead to several records with the
        // same spelling. Show it once without suppressing a distinct homophone.
        val japaneseHead = key.any { it in 'ぁ'..'ゖ' } && first.complete &&
            (first.matchesJapanese(key) || normalize(first.kana) == key)
        val source = if (japaneseHead) Language.JA else shared
        var header = when {
            japaneseHead -> first.shortJapanese(key)
            shared != null -> authored.first().summaryForm(shared, key)
            else -> null
        }
        val box = card()
        if (source != null) header?.let { box.translation(source, it.first, it.second, 18) }
        senses.forEachIndexed { index, sense ->
            if (index > 0 || source != null) box.divider()
            val repeated = source?.takeIf { language ->
                val form = sense.summaryForm(language, key)
                val previous = header ?: return@takeIf false
                val same = form.first == previous.first && (form.second.isEmpty() || form.second == previous.second)
                if (japaneseHead && sense.complete && !same) {
                    // A new homophone needs its own spelling above its Chinese gloss.
                    box.translation(language, form.first, form.second, 18)
                    header = form
                }
                sense.complete && (same || japaneseHead)
            }
            if (!sense.authored) {
                box.externalSummary(sense, key, repeated)
                return@forEachIndexed
            }
            val targets = Language.entries.filter { it != repeated }
            val primary = targets.first()
            box.translation(primary, sense.word(primary), sense.reading(primary), 22, true)
            box.addView(label(sense.label.substringAfter(" · "), 15, muted).apply {
                setPadding(0, 0, 0, 3.dp)
            })
            for (other in targets.drop(1)) {
                box.translation(other, sense.word(other), sense.reading(other), 17)
            }
        }
    }

    private fun LinearLayout.shortDefinition(title: String, body: String, source: Language) {
        val tint = if (source == Language.JA) getColor(R.color.japanese) else green
        addView(label(title, 13, tint, true).apply { setPadding(0, 11.dp, 0, 4.dp) })
        addView(label(body, 18, ink).apply {
            setPadding(0, 0, 0, 11.dp)
            setTextIsSelectable(true)
            maxLines = 3
            ellipsize = TextUtils.TruncateAt.END
        })
    }

    private fun LinearLayout.externalSummary(sense: Sense, key: String, repeated: Language?) {
        val direction = sense.direction(key)
        if (direction != null) {
            val (from, to) = direction
            val qualifier = if (sense.id.startsWith("w")) sense.label.substringAfter(" · ")
                .substringAfter(" · ", "") else ""
            val title = languageTitle(from) + " → " + languageTitle(to) +
                if (qualifier.isBlank()) "" else " · $qualifier"
            shortDefinition(title, sense.word(to), from)
            return
        }
        // Same-language Wiktionary entries store a definition in the secondary field.
        val native = when {
            sense.id.startsWith("wjj:") && normalize(sense.ja) == key -> Language.JA
            sense.id.startsWith("wzz:") && normalize(sense.zh) == key -> Language.ZH
            else -> null
        }
        if (native != null && native != repeated) {
            shortDefinition(getString(R.string.native_definition, languageTitle(native)), sense.reading(native), native)
        }
        val network = sense.label.startsWith("WordNet")
        val languages = Language.entries.filter { it != repeated && it != native && sense.word(it).isNotEmpty() }
        if (sense.label.startsWith("整词反查候选") || network && sense.id.startsWith("wn:")) {
            addView(label(sense.caption, 13, muted, true).apply { setPadding(0, 9.dp, 0, 0) })
        }
        for (language in languages) {
            val (word, reading) = sense.summaryForm(language, key)
            val primary = language == Language.ZH && sense.complete
            val extra = if (network && languages.size > 1) "" else reading
            translation(language, word, extra, if (primary) 21 else 17, primary, compact = true)
        }
    }

    // Avoid constructing hundreds of views on the UI thread for a common reading.
    private fun appendCards(senses: List<Meaning>, start: Int) {
        val end = minOf(start + 10, senses.size)
        for (i in start until end) {
            val sense = senses[i]
            val box = card()
            renderRecord(box, sense.primary, (i + 1).toString().padStart(2, '0'))
            if (sense.variants.isNotEmpty()) {
                val extra = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
                val show = getString(R.string.expand_variants, sense.variants.size)
                box.addView(label(show, 14, green, true).apply {
                    minimumHeight = 48.dp
                    gravity = Gravity.CENTER_VERTICAL
                    setOnClickListener {
                        if (extra.parent == null) {
                            if (extra.childCount == 0) {
                                for (variant in sense.variants) {
                                    extra.divider()
                                    renderRecord(extra, variant, getString(R.string.variant_prefix))
                                }
                            }
                            box.addView(extra)
                            text = getString(R.string.collapse_variants)
                        } else {
                            box.removeView(extra)
                            text = show
                        }
                    }
                })
            }
        }
        if (end < senses.size) {
            content.addView(label(getString(R.string.show_more_senses), 15, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER
                setOnClickListener {
                    content.removeView(it)
                    appendCards(senses, end)
                }
            })
        }
    }

    private fun renderRecord(box: LinearLayout, sense: Sense, prefix: String) {
        val title = sense.caption.ifEmpty { getString(R.string.default_sense_title) }
        box.addView(label("$prefix   $title", 14, green, true).apply {
            setPadding(0, 7.dp, 0, 11.dp)
        })
        box.divider()
        val wiki = sense.id.substringBefore(':').takeIf { it in wikiSources }
        val source = wiki?.last()
        box.translation(Language.ZH, sense.zh, sense.pinyin, bold = sense.complete)
        box.translation(Language.JA, sense.ja, sense.kana)
        box.translation(Language.EN, sense.en, sense.ipa)
        if (wiki != null) {
            val edition = if (wiki[1] == 't') wiki.last() else wiki[1]
            val language = if (edition == 'z') "zh" else "ja"
            val head = when (source) { 'j' -> sense.ja; 'e' -> sense.en; else -> sense.zh }
            val page = Uri.parse("https://$language.wiktionary.org/wiki/").buildUpon()
                .appendPath(head.replace(' ', '_')).build()
            box.addView(label(getString(R.string.wiktionary_source_link), 13, green).apply {
                minimumHeight = 44.dp
                gravity = Gravity.CENTER_VERTICAL
                setOnClickListener { openPage(page) }
            })
        }
    }

    private fun LinearLayout.translation(
        language: Language,
        word: String,
        reading: String,
        size: Int = 20,
        bold: Boolean = false,
        compact: Boolean = false
    ) {
        if (word.isEmpty()) return
        val text = SpannableStringBuilder(word)
        if (word != reading && reading.isNotEmpty()) {
            // Keep the beginning of a long spoken phrase with the rest of its kana.
            // Some dictionaries also store definitions in this field.
            val longKana = language == Language.JA && reading.length >= 9 &&
                reading.all { it in 'ぁ'..'ゖ' || it == 'ー' }
            text.append(if (longKana) "\n" else "   ").append(reading)
            text.setSpan(RelativeSizeSpan(0.75f), word.length, text.length, 0)
            text.setSpan(ForegroundColorSpan(muted), word.length, text.length, 0)
        }
        addView(row().apply {
            minimumHeight = 44.dp
            addView(
                label(languageTitle(language), 13, if (language == Language.JA) getColor(R.color.japanese) else green, true)
                    .apply { setPadding(0, 0, 12.dp, 0) }
            )
            addView(label(text, size, ink, bold).apply {
                setTextIsSelectable(true)
                if (compact) {
                    maxLines = 3
                    ellipsize = TextUtils.TruncateAt.END
                }
            }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            addView(speakButton(language, word), LinearLayout.LayoutParams(44.dp, 44.dp))
        })
    }

    private fun openOnline(gap: Language?) {
        val term = query.text.toString().trim()
        if (term.isEmpty()) return
        val edition = when (gap) {
            Language.JA -> "ja"
            Language.EN -> "en"
            Language.ZH -> "zh"
            null -> when (inputLanguage) {
                InputLanguage.JA -> "ja"
                InputLanguage.EN -> "en"
                InputLanguage.ZH, InputLanguage.AUTO -> "zh"
            }
        }
        val uri = Uri.parse("https://$edition.wiktionary.org/w/index.php").buildUpon()
            .appendQueryParameter("search", term).build()
        openPage(uri)
    }

    private fun openPage(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, R.string.no_browser, Toast.LENGTH_SHORT).show()
        }
    }

    @Deprecated("Framework file picker")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == OfflineUpdate.REQUEST && resultCode == RESULT_OK) {
            data?.data?.let { OfflineUpdate.update(this, it) }
        }
    }

    override fun onDestroy() {
        cancelPendingHistory()
        speaker.close()
        searches.close()
        super.onDestroy()
    }

    companion object {
        private const val STATE_DETAILED = "detailed"
        private const val STATE_INPUT_LANGUAGE = "input_language"
        private const val HISTORY_COMMIT_MS = 800L
        private const val MAX_VISIBLE_HISTORY = 8
    }
}
