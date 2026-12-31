package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.os.Looper
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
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
import java.io.File
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class DictionaryTest {
    @Test fun worksFromBundledPack() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dictionary ->
            fun ids(term: String) = dictionary.find(term).senses.map { it.id }.filter { ':' !in it }
            assertEquals(listOf("bank-money", "bank-river"), ids(" ＢＡＮＫ "))
            assertEquals(listOf("man", "fine"), ids("大丈夫"))
            assertEquals(listOf("eat"), ids("食べました"))
            assertEquals(listOf("run", "operate"), ids("ran"))
            for (query in listOf("りんご", "ﾘﾝｺﾞ", "苹果", "蘋果", "apple", "ping guo", "píngguǒ")) {
                assertEquals(query, listOf("apple"), ids(query))
            }
            assertFalse(dictionary.find("libr").exact)
            assertEquals(listOf("library"), ids("libr"))
            assertTrue(dictionary.find("%' OR 1=1").senses.isEmpty())
            assertTrue(dictionary.find("  ").senses.isEmpty())
        }
    }

    @Test fun aliasesAreDeduplicatedAndRepeatedLookupsStayInMemory() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dictionary ->
            val prefix = if (BuildConfig.FULL_LEXICON) "librar" else "b"
            val result = dictionary.find(prefix)
            assertFalse(result.exact)
            assertEquals(5, result.senses.size)
            assertEquals(5, result.senses.distinctBy { it.id }.size)
            assertSame(result, dictionary.find(" " + prefix.uppercase() + " "))
            val exact = dictionary.find("食べました")
            assertTrue(exact.exact)
            assertSame(exact, dictionary.find(" 食べました "))
            assertEquals(listOf("letter", "paper"), dictionary.find("手紙").senses.take(2).map { it.id })
        }
    }

    @Test fun licensedDictionariesAreLocalAndSeparate() {
        val context = RuntimeEnvironment.getApplication()
        LocalDictionary(context).use { dictionary ->
            if (!BuildConfig.FULL_LEXICON) {
                assertFalse(dictionary.find("海豚").exact)
                return
            }
            val results = dictionary.find("海豚")
            assertTrue(results.exact)
            assertTrue(results.senses.any { it.id.startsWith("cc:") && it.en == "dolphin" && it.ja.isEmpty() })
            assertTrue(results.senses.any { it.id.startsWith("jm:") && "いるか" in it.ja && it.zh.isEmpty() })
            assertTrue(dictionary.find("ｵﾆｷﾞﾘ").senses.any { "rice ball" in it.en })
            assertTrue(dictionary.find("yu3 zhou4").senses.any { it.zh == "宇宙" })
            assertTrue(dictionary.find("人工智能").senses.any { "artificial intelligence" in it.en })
            for (query in listOf("海豚", "dolphin", "ドルフィン")) {
                assertTrue(query, dictionary.find(query).senses.any {
                    it.id == "wn:02068974-n" && it.zh == "海豚" && it.en == "dolphin" && "ドルフィン" in it.ja
                })
            }
            assertTrue(dictionary.find("mice").senses.any { it.id.startsWith("wn:") && "mouse" in it.en })
            assertTrue(dictionary.find("bank").senses.size > 10)
            assertTrue(dictionary.find("bank").senses.none { "bankrupt" in it.en })
        }
    }

    @Test fun creditsRemainAccessibleFromSearch() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            activity.findViewById<View>(R.id.sources).performClick()
            val list = ShadowAlertDialog.getLatestAlertDialog()
            if (BuildConfig.FULL_LEXICON) {
                shadowOf(list).clickOnItem(0)
                val page = ShadowAlertDialog.getLatestAlertDialog()
                val text = page.findViewById<TextView>(android.R.id.message).text.toString()
                for (source in listOf("JMdict", "CC-CEDICT", "WordNet", "CC BY-SA 4.0")) {
                    assertTrue(source, source in text)
                }
                page.getButton(AlertDialog.BUTTON_POSITIVE).performClick()
                shadowOf(Looper.getMainLooper()).idle()
                assertTrue(ShadowAlertDialog.getLatestAlertDialog().isShowing)
            } else assertTrue(list.isShowing)
            assertNull(shadowOf(activity).nextStartedActivity)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun directAccessRetiresOnlyOldGeneratedCopies() {
        val context = RuntimeEnvironment.getApplication()
        val directory = File(context.noBackupFilesDir, "lexicon").apply { mkdirs() }
        val legacy = File(directory, "dictionary-1720123456789.db").apply { writeText("legacy") }
        val v02 = File(directory, "dictionary-" + "a".repeat(64) + ".db").apply { writeText("v0.2") }
        val user = File(directory, "dictionary-custom.db").apply { writeText("custom") }
        LocalDictionary(context).use { assertTrue(it.find("bank").exact) }
        assertFalse(legacy.exists())
        assertFalse(v02.exists())
        LocalDictionary(context).use { assertTrue(it.find("食べる").exact) }
        assertEquals(listOf(user), directory.listFiles()!!.toList())
    }

    private fun texts(view: View): List<TextView> = when (view) {
        is TextView -> listOf(view)
        is ViewGroup -> (0 until view.childCount).flatMap { texts(view.getChildAt(it)) }
        else -> emptyList()
    }

    private fun Activity.waitFor(text: String): TextView {
        repeat(100) {
            shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(110))
            val views = texts(findViewById(R.id.content))
            views.firstOrNull { it.text.startsWith(text) }?.let { return it }
            Thread.sleep(10)
        }
        throw AssertionError("Missing $text, got " + texts(findViewById(R.id.content)).map { it.text })
    }

    @Test fun manyMeaningsCanBeExpandedWithoutLosingResults() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val senses = (1..21).map { Sense("test-$it", "义项", "词-$it", "cí", "word", "", "言葉", "ことば") }
            activity.showResults(Results(true, senses))
            fun cards() = texts(activity.findViewById(R.id.content)).count { it.text.startsWith("词-") }
            assertEquals(10, cards())
            activity.waitFor("显示更多义项").performClick()
            assertEquals(20, cards())
            activity.waitFor("显示更多义项").performClick()
            assertEquals(21, cards())
            assertFalse(texts(activity.findViewById(R.id.content)).any { it.text == "显示更多义项" })
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun lookupsStayLocalUntilLinkTapped() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            activity.waitFor("试试这些词")
            input.setText("bank")
            activity.waitFor("银行")
            activity.waitFor("河岸")
            repeat(25) { input.setText(if (it % 2 == 0) "图书馆" else "bank") }
            input.setText("リンゴ")
            activity.waitFor("苹果")
            assertFalse(texts(activity.findViewById(R.id.content)).any {
                it.text.startsWith("银行") || it.text.startsWith("图书馆")
            })
            input.setText("未收录 & A+B?")
            activity.waitFor("未找到匹配词")
            assertNull(shadowOf(activity).nextStartedActivity)
            activity.waitFor("查维基词典").performClick()
            val intent = shadowOf(activity).nextStartedActivity
            assertEquals(Intent.ACTION_VIEW, intent.action)
            assertEquals("zh.wiktionary.org", intent.data?.host)
            assertEquals(input.text.toString(), intent.data?.getQueryParameter("search"))
            activity.findViewById<View>(R.id.clear).performClick()
            activity.waitFor("试试这些词")
        } finally {
            controller.pause().stop().destroy()
        }
    }
}
