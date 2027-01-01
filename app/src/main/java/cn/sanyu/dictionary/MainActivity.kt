package cn.sanyu.dictionary

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.Context
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.text.Editable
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
    private val ink get() = getColor(R.color.ink)
    private val muted get() = getColor(R.color.muted)
    private val green get() = getColor(R.color.accent)
    private val wikiSources = setOf("wzz", "wjj", "wzj", "wjz", "wje", "wze")
    private val rule get() = getColor(R.color.rule)
    private val Int.dp get() = (this * resources.displayMetrics.density).roundToInt()

    override fun attachBaseContext(base: Context) {
        super.attachBaseContext(base)
        base.nightOverride()?.let { applyOverrideConfiguration(it) }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        setContentView(R.layout.activity_main)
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

    private fun refresh() {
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
        listOf("猫の手も借りたい" to "日语惯用语", "塞翁失马" to "中文成语",
            "break the ice" to "英语习语", "大丈夫" to "中日同形词", "bank" to "一词多义").forEachIndexed { index, (word, hint) ->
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
        message(if (BuildConfig.FULL_LEXICON) "词库已内置，可离线查词。试试拼音、假名或英文原形。"
                else "示例版含基础词条和专题词卡。")
    }

    private fun message(text: String) {
        content.addView(label(text, 14, muted).apply {
            setLineSpacing(4.dp.toFloat(), 1f)
            setPadding(2.dp, 6.dp, 2.dp, 0)
        })
    }

    private fun heading(title: String) {
        content.addView(row().apply {
            addView(label(title, 14, muted).apply {
                accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            addView(label(getString(R.string.online), 14, green, true).apply {
                minimumHeight = 48.dp
                gravity = Gravity.CENTER_VERTICAL
                contentDescription = getString(R.string.online_desc)
                setOnClickListener { openOnline() }
            })
        })
    }

    internal fun showResults(results: Results) {
        content.removeAllViews()
        if (results.senses.isEmpty()) {
            heading("未找到匹配词")
            message("本地词库暂未收录。可以试试原形或其他写法，也可以点上方链接在线查询。")
            return
        }
        heading(when {
            results.exact -> "本地 · ${results.senses.size} 条结果"
            results.baseForms.isNotEmpty() -> "可能的原形 · " + results.baseForms.joinToString("、")
            else -> "前缀匹配 · 相关词"
        })
        appendCards(results.senses, 0)
    }

    // Avoid constructing hundreds of views on the UI thread for a common reading.
    private fun appendCards(senses: List<Sense>, start: Int) {
        val end = minOf(start + 10, senses.size)
        for (i in start until end) {
            val sense = senses[i]
            val box = card()
            val title = when {
                sense.id.startsWith("expr:") -> "自编 · " + sense.label
                BuildConfig.FULL_LEXICON && ':' !in sense.id -> "自编 · " + sense.label
                else -> sense.label
            }
            box.addView(label("${(i + 1).toString().padStart(2, '0')}   $title", 14, green, true).apply {
                setPadding(0, 7.dp, 0, 11.dp)
            })
            box.divider()
            val wiki = sense.id.substringBefore(':').takeIf { it in wikiSources }
            val source = wiki?.last()
            val japaneseFirst = sense.id.startsWith("jm:") || source == 'j'
            if (japaneseFirst) box.translation("日", sense.ja, sense.kana)
            if (source == 'e') box.translation("英", sense.en, sense.ipa)
            box.translation("中", sense.zh, sense.pinyin)
            if (source != 'e') box.translation("英", sense.en, sense.ipa)
            if (!japaneseFirst) box.translation("日", sense.ja, sense.kana)
            if (wiki != null) {
                val language = if (wiki[1] == 'z') "zh" else "ja"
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

    private fun LinearLayout.translation(language: String, word: String, reading: String) {
        if (word.isEmpty()) return
        val text = SpannableStringBuilder(word)
        if (word != reading && reading.isNotEmpty()) {
            text.append("   ").append(reading)
            text.setSpan(RelativeSizeSpan(0.75f), word.length, text.length, 0)
            text.setSpan(ForegroundColorSpan(muted), word.length, text.length, 0)
        }
        addView(row().apply {
            minimumHeight = 44.dp
            addView(label(language, 13, muted), 35.dp, WRAP_CONTENT)
            addView(label(text, 20, ink).apply { setTextIsSelectable(true) })
        })
    }

    private fun openOnline() {
        val term = query.text.toString().trim()
        if (term.isEmpty()) return
        val uri = Uri.parse("https://zh.wiktionary.org/w/index.php").buildUpon()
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

    override fun onDestroy() {
        searches.close()
        super.onDestroy()
    }
}
