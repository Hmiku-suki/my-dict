package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageButton
import android.widget.TextView
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlertDialog
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "zh")
class FeatureIterationTest {

    private fun views(view: View): List<View> = when (view) {
        is ViewGroup -> listOf(view) + (0 until view.childCount).flatMap { views(view.getChildAt(it)) }
        else -> listOf(view)
    }

    private fun texts(view: View): List<TextView> = views(view).filterIsInstance<TextView>()

    private fun Activity.waitFor(text: String): TextView {
        repeat(100) {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(110))
            texts(findViewById(R.id.content)).firstOrNull { it.text.startsWith(text) }?.let { return it }
            Thread.sleep(10)
        }
        throw AssertionError("Missing $text, got " + texts(findViewById(R.id.content)).map { it.text })
    }

    @Test fun inputLanguageDisambiguatesHomographsAndIsolatesCache() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            val autoTegami = dict.find("手紙", InputLanguage.AUTO)
            val jaTegami = dict.find("手紙", InputLanguage.JA)
            val zhTegami = dict.find("手紙", InputLanguage.ZH)
            assertEquals("letter", autoTegami.senses.first().id)
            assertEquals("letter", jaTegami.senses.first().id)
            assertEquals("paper", zhTegami.senses.first().id)
            assertNotSame(jaTegami, zhTegami)

            val zhDaijoubu = dict.find("大丈夫", InputLanguage.ZH)
            val jaDaijoubu = dict.find("大丈夫", InputLanguage.JA)
            assertEquals("man", zhDaijoubu.senses.first().id)
            assertEquals("fine", jaDaijoubu.senses.first().id)

            if (BuildConfig.FULL_LEXICON) {
                // Explicit JA mode resolves colliding and 2-letter romaji directly to kana.
                val jaSuki = dict.find("suki", InputLanguage.JA)
                assertEquals("すき", jaSuki.matchedForm)
                assertEquals("好き", jaSuki.senses.first().japaneseHead)

                val jaAi = dict.find("ai", InputLanguage.JA)
                assertEquals("あい", jaAi.matchedForm)
                assertTrue(jaAi.senses.any { it.complete && it.matchesJapanese("あい") })

                val jaPan = dict.find("pan", InputLanguage.JA)
                assertEquals("ぱん", jaPan.matchedForm)

                // Explicit EN mode keeps English headword ahead and does not offer Japanese reading suggestions.
                val enSuki = dict.find("suki", InputLanguage.EN)
                assertTrue(enSuki.suggestions.isEmpty())

                // Explicit ZH mode prioritizes Chinese pinyin entries over colliding English words.
                val zhShe = dict.find("she", InputLanguage.ZH)
                assertTrue(zhShe.senses.first().matchesChinese("she"))
                val enShe = dict.find("she", InputLanguage.EN)
                assertTrue(enShe.senses.first().matchesEnglish("she"))
            }
        }
    }

    @Test fun inputLanguageSelectorUpdatesHintPersistsAndGuidesOnlineFallback() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val selector = activity.findViewById<TextView>(R.id.input_language)
            val input = activity.findViewById<EditText>(R.id.query)
            assertEquals("自动 ▾", selector.text.toString())
            assertEquals("输入中文、英语或日语", input.hint.toString())

            // Switch to Japanese
            selector.performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            assertEquals(0, dialog.listView.checkedItemPosition)
            dialog.listView.performItemClick(null, 2, 2L)
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals("日语 ▾", selector.text.toString())
            assertEquals("输入日语、假名或罗马音", input.hint.toString())

            // Unknown query should open ja.wiktionary.org in JA mode
            input.setText("未收录的日语词")
            activity.waitFor("未找到匹配词")
            activity.waitFor("在线查词").performClick()
            val jaIntent = shadowOf(activity).nextStartedActivity
            assertEquals("ja.wiktionary.org", jaIntent.data?.host)

            // Switch to English and check en.wiktionary.org
            selector.performClick()
            ShadowAlertDialog.getLatestAlertDialog().listView.performItemClick(null, 3, 3L)
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals("英语 ▾", selector.text.toString())
            activity.waitFor("未找到匹配词")
            activity.waitFor("在线查词").performClick()
            val enIntent = shadowOf(activity).nextStartedActivity
            assertEquals("en.wiktionary.org", enIntent.data?.host)
        } finally {
            controller.pause().stop().destroy()
        }

        // Preference survives app relaunch
        val relaunched = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val selector = relaunched.get().findViewById<TextView>(R.id.input_language)
            assertEquals("英语 ▾", selector.text.toString())
        } finally {
            relaunched.pause().stop().destroy()
        }
    }

    @Test fun inputLanguageReordersHomographComparisonCard() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val selector = activity.findViewById<TextView>(R.id.input_language)
            val input = activity.findViewById<EditText>(R.id.query)

            // Select Chinese
            selector.performClick()
            ShadowAlertDialog.getLatestAlertDialog().listView.performItemClick(null, 1, 1L)
            shadowOf(Looper.getMainLooper()).idle()

            input.setText("手紙")
            activity.waitFor("卫生纸")
            val labels = texts(activity.findViewById(R.id.content)).map { it.text.toString() }
            assertTrue(labels.indexOf("中文") < labels.indexOf("日语"))
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun speakableTextSanitizesDictionaryAnnotationsAndSpeakButtonsExist() {
        assertEquals("银行", speakableText(Language.ZH, "银行／銀行（机构）"))
        assertEquals("焼き芋", speakableText(Language.JA, "焼き芋、焼芋【やきいも】"))
        assertEquals("bank, depository", speakableText(Language.EN, "bank, depository; financial institution"))
        assertEquals(100, speakableText(Language.EN, "a".repeat(150)).length)

        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            activity.findViewById<EditText>(R.id.query).setText("bank")
            activity.waitFor("银行")
            val buttons = views(activity.findViewById(R.id.content)).filterIsInstance<ImageButton>()
            val descriptions = buttons.mapNotNull { it.contentDescription?.toString() }
            assertTrue(descriptions.contains("朗读中文"))
            assertTrue(descriptions.contains("朗读日语"))
            assertTrue(descriptions.contains("朗读英语"))
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun incomingProcessTextAndShareIntentsTriggerLookup() {
        assertNull(extractIncomingQuery(null))
        assertNull(extractIncomingQuery(Intent(Intent.ACTION_MAIN)))
        assertNull(extractIncomingQuery(Intent(Intent.ACTION_PROCESS_TEXT).putExtra(Intent.EXTRA_PROCESS_TEXT, "   ")))
        assertEquals(
            "break the ice",
            extractIncomingQuery(
                Intent(Intent.ACTION_PROCESS_TEXT).putExtra(Intent.EXTRA_PROCESS_TEXT, "  break\n  the\tice  ")
            )
        )
        assertEquals(
            120,
            extractIncomingQuery(
                Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, "a".repeat(150))
            )?.length
        )
        assertNull(
            extractIncomingQuery(
                Intent(Intent.ACTION_SEND).setType("image/png").putExtra(Intent.EXTRA_TEXT, "bank")
            )
        )

        val processIntent = Intent(Intent.ACTION_PROCESS_TEXT)
            .setType("text/plain")
            .putExtra(Intent.EXTRA_PROCESS_TEXT, "bank")
        val controller = Robolectric.buildActivity(MainActivity::class.java, processIntent).setup()
        try {
            val activity = controller.get()
            assertEquals("bank", activity.findViewById<EditText>(R.id.query).text.toString())
            activity.waitFor("银行")

            val shareIntent = Intent(Intent.ACTION_SEND)
                .setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, "苹果")
            controller.newIntent(shareIntent)
            assertEquals("苹果", activity.findViewById<EditText>(R.id.query).text.toString())
            activity.waitFor("apple")
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun searchHistoryPersistsDeduplicatesCapsAndCanBeClearedInUi() {
        val history = SearchHistory(RuntimeEnvironment.getApplication())
        assertTrue(history.items().isEmpty())
        repeat(25) { i -> history.record("word-$i") }
        assertEquals(SearchHistory.MAX_ITEMS, history.items().size)
        assertEquals("word-24", history.items().first())
        history.record("word-10")
        assertEquals("word-10", history.items().first())
        assertEquals(1, history.items().count { it == "word-10" })
        history.remove("word-10")
        assertFalse("word-10" in history.items())
        history.clear()
        assertTrue(history.items().isEmpty())

        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            input.setText("bank")
            input.onEditorAction(EditorInfo.IME_ACTION_SEARCH)
            activity.waitFor("银行")

            // Clearing input shows recent searches section on home screen
            activity.findViewById<View>(R.id.clear).performClick()
            activity.waitFor("最近查询")
            assertTrue(texts(activity.findViewById(R.id.content)).any { it.text == "bank" })

            // Tap Clear history and confirm
            activity.waitFor("清空").performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick()
            shadowOf(Looper.getMainLooper()).idle()
            assertFalse(texts(activity.findViewById(R.id.content)).any { it.text == "最近查询" })
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun typingDoesNotClearPreviousResultsBeforeAsyncReplyArrives() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            input.setText("bank")
            activity.waitFor("银行")

            // Immediately after typing a new query, previous views stay rendered until new result arrives
            input.setText("apple")
            val content = activity.findViewById<ViewGroup>(R.id.content)
            assertTrue(content.childCount > 0)
            activity.waitFor("苹果")
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test @Config(qualifiers = "en")
    fun englishLocalizationRendersEnglishUi() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            assertEquals("SanYu Dictionary", activity.getString(R.string.title))
            assertEquals("Auto ▾", activity.findViewById<TextView>(R.id.input_language).text.toString())
            assertEquals("Search Chinese, English, or Japanese", activity.findViewById<EditText>(R.id.query).hint.toString())
            activity.waitFor("Try these words")
            activity.findViewById<View>(R.id.sources).performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            assertEquals("Sources & Licenses", shadowOf(dialog).title.toString())
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test @Config(qualifiers = "ja")
    fun japaneseLocalizationRendersJapaneseUi() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            assertEquals("三語辞典", activity.getString(R.string.title))
            assertEquals("自動 ▾", activity.findViewById<TextView>(R.id.input_language).text.toString())
            assertEquals("中国語・英語・日本語を入力", activity.findViewById<EditText>(R.id.query).hint.toString())
            activity.waitFor("おすすめの語")
            activity.findViewById<View>(R.id.sources).performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            assertEquals("出典とライセンス", shadowOf(dialog).title.toString())
        } finally {
            controller.pause().stop().destroy()
        }
    }
}
