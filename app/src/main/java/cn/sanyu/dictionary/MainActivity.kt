package cn.sanyu.dictionary

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.text.Editable
import android.text.Layout
import android.text.TextUtils
import android.text.SpannableStringBuilder
import android.text.TextWatcher
import android.text.style.ForegroundColorSpan
import android.text.style.RelativeSizeSpan
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import kotlin.math.roundToInt

class MainActivity : Activity() {
    private lateinit var searches: SearchController
    private lateinit var query: EditText
    private lateinit var clear: View
    private lateinit var content: LinearLayout
    private lateinit var scroll: ScrollView
    private val contrasts by lazy { resources.comparisons() }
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
        query = findViewById(R.id.query)
        clear = findViewById(R.id.clear)
        content = findViewById(R.id.content)
        scroll = findViewById(R.id.scroll)
        searches = SearchController(applicationContext) { outcome ->
            if (!isFinishing && !isDestroyed) {
                outcome.onSuccess { showResults(it) }.onFailure {
                    Log.e("LocalDictionary", "Local lookup failed", it)
                    heading("词库读取失败")
                    message("请确认设备有可用空间，再重新输入。")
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
            hideKeyboard()
            true
        }
        query.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) = refresh()
        })
        refresh()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean("detailed", detailed)
    }

    override fun onRestoreInstanceState(state: Bundle) {
        super.onRestoreInstanceState(state)
        // Restoring the EditText triggers refresh before its asynchronous lookup returns.
        detailed = state.getBoolean("detailed")
    }

    private fun refresh() {
        detailed = false
        searches.submit(query.text.toString())
        clear.visibility = if (query.text.isEmpty()) View.GONE else View.VISIBLE
        content.removeAllViews()
        scroll.scrollTo(0, 0)
        if (query.text.isBlank()) showExamples()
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

    private fun showExamples() {
        content.addView(label("试试这些词", 14, muted).apply {
            setPadding(2.dp, 15.dp, 0, 14.dp)
        })
        val box = card()
        listOf("手紙" to "中日同形词", "bank" to "一词多义", "猫の手も借りたい" to "日语惯用语",
            "塞翁失马" to "中文成语", "break the ice" to "英语习语").forEachIndexed { index, (word, hint) ->
            if (index > 0) box.divider()
            box.addView(row().apply {
                minimumHeight = 62.dp
                addView(label(word, 19, ink), LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
                addView(label(hint, 14, muted))
                addView(label("  ›", 22, green))
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener {
                    query.setText(word)
                    query.setSelection(word.length)
                    hideKeyboard()
                }
            })
        }
        message(if (BuildConfig.FULL_LEXICON) "已内置离线词库，支持拼音、假名和日语罗马音。"
                else "示例版含基础词条和专题词卡。")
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
            val action = if (gap == null) getString(R.string.online) else "补查${gap.title} ↗"
            addView(label(action, 14, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER_VERTICAL
                contentDescription = if (gap == null) getString(R.string.online_desc)
                    else "在外部浏览器补查${gap.title}"
                setOnClickListener { openOnline(gap) }
            })
        })
    }

    internal fun showResults(results: Results) {
        content.removeAllViews()
        if (results.senses.isEmpty()) {
            if (results.suggestions.isNotEmpty()) {
                heading("你想查的是")
                spellingChoices(results.suggestions)
            } else {
                heading("未找到匹配词")
                message("本地词库暂未收录。可以试试原形或其他写法，也可以点上方链接在线查询。")
            }
            return
        }
        if (!results.resolved) {
            heading("前缀匹配 · 相关词")
            spellingChoices(results.suggestions, "试试")
            appendCards(results.meanings, 0)
            return
        }
        val gap = Language.entries.firstOrNull { language ->
            results.senses.none { it.word(language).isNotBlank() }
        }
        heading(viewTabs(results), gap)
        val kana = results.suggestions.firstOrNull()?.any { it in 'ぁ'..'ゖ' } == true
        spellingChoices(results.suggestions, if (kana) "按日语读音查" else "试试")
        renderMeanings(results)
    }

    private fun spellingChoices(terms: List<String>, hint: String = "") {
        for (term in terms) {
            val prompt = if (hint.isEmpty()) term else "$hint · $term"
            content.addView(label("$prompt   ›", 16, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER_VERTICAL
                contentDescription = "查询 $term"
                setBackgroundResource(android.R.drawable.list_selector_background)
                setOnClickListener {
                    query.setText(term)
                    query.setSelection(term.length)
                    hideKeyboard()
                }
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
            tab("速览", false)
            tab("全部 $count", true)
        }
    }

    private fun renderMeanings(results: Results) {
        val typed = normalize(query.text.toString())
        val notes = buildList {
            results.matchedForm?.let {
                val method = if (typed.any { c -> c in '一'..'鿿' }) "另一种写法" else "罗马音"
                add("$method · $it")
            }
            if (results.baseForms.isNotEmpty()) add("可能的原形 · " + results.baseForms.joinToString("、"))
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
        val pair = if (results.exact) contrasts[key] else null
        if (pair != null) compareLanguages(pair) else summarize(key, results.meanings.summary(key))
    }

    private fun compareLanguages(pair: List<Usage>) {
        val box = card()
        pair.forEachIndexed { index, usage ->
            if (index > 0) box.divider()
            box.addView(row().apply {
                setPadding(0, 12.dp, 0, 0)
                val japanese = usage.language == "日语"
                val tint = getColor(if (japanese) R.color.japanese else R.color.accent)
                addView(label(usage.language, 14, tint, true).apply {
                    setPadding(9.dp, 4.dp, 9.dp, 4.dp)
                    background = GradientDrawable().apply {
                        setColor(getColor(if (japanese) R.color.japanese_bg else R.color.chinese_bg))
                        cornerRadius = 7.dp.toFloat()
                    }
                })
                addView(label(usage.word + "   " + usage.reading, 16, muted).apply {
                    setPadding(12.dp, 0, 0, 0)
                    setTextIsSelectable(true)
                })
            })
            box.addView(label(usage.meaning, 23, ink, true).apply {
                setPadding(0, 10.dp, 0, 5.dp)
                setTextIsSelectable(true)
            })
            box.translation("英语", usage.english, "", 16)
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
        if (source != null) header?.let { box.translation(source.title, it.first, it.second, 18) }
        senses.forEachIndexed { index, sense ->
            if (index > 0 || source != null) box.divider()
            val repeated = source?.takeIf { language ->
                val form = sense.summaryForm(language, key)
                val previous = header ?: return@takeIf false
                val same = form.first == previous.first && (form.second.isEmpty() || form.second == previous.second)
                if (japaneseHead && sense.complete && !same) {
                    // A new homophone needs its own spelling above its Chinese gloss.
                    box.translation(language.title, form.first, form.second, 18)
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
            box.translation(primary.title, sense.word(primary), sense.reading(primary), 22, true)
            box.addView(label(sense.label.substringAfter(" · "), 15, muted).apply {
                setPadding(0, 0, 0, 3.dp)
            })
            for (other in targets.drop(1)) {
                box.translation(other.title, sense.word(other), sense.reading(other), 17)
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
            val title = from.title + " → " + to.title +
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
            shortDefinition(native.title + "释义", sense.reading(native), native)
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
            translation(language.title, word, extra, if (primary) 21 else 17, primary, compact = true)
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
                val show = "展开同义记录（${sense.variants.size}）"
                box.addView(label(show, 14, green, true).apply {
                    minimumHeight = 48.dp
                    gravity = Gravity.CENTER_VERTICAL
                    setOnClickListener {
                        if (extra.parent == null) {
                            if (extra.childCount == 0) {
                                for (variant in sense.variants) {
                                    extra.divider()
                                    renderRecord(extra, variant, "同义")
                                }
                            }
                            box.addView(extra)
                            text = "收起同义记录"
                        } else {
                            box.removeView(extra)
                            text = show
                        }
                    }
                })
            }
        }
        if (end < senses.size) {
            content.addView(label("显示更多义项", 15, green, true).apply {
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
        val title = sense.caption.ifEmpty { "释义" }
        box.addView(label("$prefix   $title", 14, green, true).apply {
            setPadding(0, 7.dp, 0, 11.dp)
        })
        box.divider()
        val wiki = sense.id.substringBefore(':').takeIf { it in wikiSources }
        val source = wiki?.last()
        box.translation("中文", sense.zh, sense.pinyin, bold = sense.complete)
        box.translation("日语", sense.ja, sense.kana)
        box.translation("英语", sense.en, sense.ipa)
        if (wiki != null) {
            val edition = if (wiki[1] == 't') wiki.last() else wiki[1]
            val language = if (edition == 'z') "zh" else "ja"
            val head = when (source) { 'j' -> sense.ja; 'e' -> sense.en; else -> sense.zh }
            val page = Uri.parse("https://$language.wiktionary.org/wiki/").buildUpon()
                .appendPath(head.replace(' ', '_')).build()
            box.addView(label("原词条与贡献者 ↗", 13, green).apply {
                minimumHeight = 44.dp
                gravity = Gravity.CENTER_VERTICAL
                setOnClickListener { openPage(page) }
            })
        }
    }

    private fun LinearLayout.translation(language: String, word: String, reading: String,
                                         size: Int = 20, bold: Boolean = false, compact: Boolean = false) {
        if (word.isEmpty()) return
        val text = SpannableStringBuilder(word)
        if (word != reading && reading.isNotEmpty()) {
            // Keep the beginning of a long spoken phrase with the rest of its kana.
            // Some dictionaries also store definitions in this field.
            val longKana = language == Language.JA.title && reading.length >= 9 &&
                reading.all { it in 'ぁ'..'ゖ' || it == 'ー' }
            text.append(if (longKana) "\n" else "   ").append(reading)
            text.setSpan(RelativeSizeSpan(0.75f), word.length, text.length, 0)
            text.setSpan(ForegroundColorSpan(muted), word.length, text.length, 0)
        }
        addView(row().apply {
            minimumHeight = 44.dp
            addView(label(language, 13, if (language == "日语") getColor(R.color.japanese) else green, true)
                .apply { setPadding(0, 0, 12.dp, 0) })
            addView(label(text, size, ink, bold).apply {
                setTextIsSelectable(true)
                if (compact) {
                    maxLines = 3
                    ellipsize = TextUtils.TruncateAt.END
                }
            }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        })
    }

    private fun openOnline(gap: Language?) {
        val term = query.text.toString().trim()
        if (term.isEmpty()) return
        val edition = when (gap) {
            Language.JA -> "ja"
            Language.EN -> "en"
            else -> "zh"
        }
        val uri = Uri.parse("https://$edition.wiktionary.org/w/index.php").buildUpon()
            .appendQueryParameter("search", term).build()
        openPage(uri)
    }

    private fun openPage(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri))
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "未找到可打开链接的浏览器", Toast.LENGTH_SHORT).show()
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
        searches.close()
        super.onDestroy()
    }
}
