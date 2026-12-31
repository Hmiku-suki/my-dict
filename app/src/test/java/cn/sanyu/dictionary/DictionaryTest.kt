package cn.sanyu.dictionary

import android.app.Activity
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
import java.io.File
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class DictionaryTest {
    @Test fun worksFromBundledDatabase() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dictionary ->
            fun ids(term: String) = dictionary.find(term).senses.map { it.id }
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
            val result = dictionary.find("b")
            assertFalse(result.exact)
            assertEquals(5, result.senses.size)
            assertEquals(5, result.senses.distinctBy { it.id }.size)
            assertSame(result, dictionary.find(" Ｂ "))
            val exact = dictionary.find("bank")
            assertTrue(exact.exact)
            assertSame(exact, dictionary.find("BANK"))
            assertEquals(listOf("letter", "paper"), dictionary.find("手紙").senses.map { it.id })
        }
    }

    @Test fun dictionaryIsReusedAndLegacyCopyIsRetired() {
        val context = RuntimeEnvironment.getApplication()
        val directory = File(context.noBackupFilesDir, "lexicon").apply { mkdirs() }
        val legacy = File(directory, "dictionary-123.db").apply { writeText("legacy") }
        val digest = context.assets.open("dictionary.sha256").bufferedReader().use { it.readText().trim() }
        val installed = File(directory, "dictionary-$digest.db")
        LocalDictionary(context).use { assertTrue(it.find("bank").exact) }
        assertTrue(installed.isFile)
        assertFalse(legacy.exists())
        assertTrue(installed.setLastModified(1000000000000L))
        LocalDictionary(context).use { assertTrue(it.find("食べる").exact) }
        assertEquals(1000000000000L, installed.lastModified())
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
