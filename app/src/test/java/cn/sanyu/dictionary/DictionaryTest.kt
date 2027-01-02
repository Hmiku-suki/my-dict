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
@Config(sdk = [35], qualifiers = "zh")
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

    @Test fun oneIndexContainsBothOriginalAndEnrichedMeanings() {
        val context = RuntimeEnvironment.getApplication()
        LocalDictionary(context).use { dictionary ->
            if (!BuildConfig.FULL_LEXICON) {
                assertFalse(dictionary.find("海豚").exact)
                return
            }
            val results = dictionary.find("海豚")
            assertTrue(results.exact)
            assertTrue(results.senses.any { it.id.startsWith("cc:") && it.zh == "海豚" && it.en == "dolphin" && it.ja == "ドルフィン" })
            assertTrue(results.senses.any { it.id.startsWith("jm:") && "いるか" in it.ja && "海豚" in it.zh })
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

    @Test fun formerlyJapaneseEnglishOnlyIsNowTheSameOfflineRecordInThreeLanguages() {
        if (!BuildConfig.FULL_LEXICON) return
        val context = RuntimeEnvironment.getApplication()
        assertEquals(listOf("trilingual.syd"), context.assets.list("")!!.filter { it.endsWith(".syd") })
        LocalDictionary(context).use { dictionary ->
            for (query in listOf("焼き芋", "やきいも", "烤红薯", "roasted sweet potato")) {
                val hit = dictionary.find(query)
                assertTrue(query, hit.exact)
                val s = hit.senses.first { it.id == "jm:1350460:1" }
                assertEquals("烤红薯", s.zh)
                assertTrue(s.en.contains("roasted sweet potato"))
                assertEquals("焼き芋" to "やきいも", s.shortJapanese(normalize(query)))
                assertNull(s.direction(normalize(query)))
            }
            val meanings = dictionary.find("大丈夫").senses.filter { it.id.startsWith("jm:1414150:") }
            assertTrue(meanings.any { "婉拒" in it.zh && "no thanks" in it.en })
            assertTrue(meanings.any { "没事" in it.zh && "safe" in it.en })
            assertTrue(dictionary.find("取り戻しました").senses.any { it.complete && "取回" in it.zh })
        }
    }

    @Test fun projectedGlossDoesNotDisplaceAnOriginalThreeWayConcept() {
        val direct = Sense("wn:1", "WordNet · 名词 · 同概念候选", "秒", "", "second", "", "秒", "")
        val projected = direct.copy(id = "wn:2", zh = "次品", ja = "二級品", label = direct.label + " · 补译")
        val result = combine("second", listOf(Results(true, listOf(projected, direct))))
        assertEquals(listOf(direct, projected), result.senses)
        val reference = projected.copy(label = direct.label + " · 参考补译")
        val head = direct.copy(id = "wze:123:1", label = "英→中", ja = "")
        assertTrue(reference.complete)
        assertFalse(reference.rankedComplete)
        assertEquals(head, combine("second", listOf(Results(true, listOf(reference, head)))).senses.first())
    }

    @Test fun fillsAllThreeDirectionsAndPreservesDistinctSenses() {
        if (!BuildConfig.FULL_LEXICON) return
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dictionary ->
            fun sense(query: String, id: String): Sense {
                val hit = dictionary.find(query)
                assertTrue(query, hit.exact)
                return hit.senses.single { it.id == id }.also { assertTrue(it.complete) }
            }
            assertTrue("白白浪费" in sense("猫に小判", "jm:1467650:1").zh)
            assertEquals("ミルクティー", sense("milk tea", "wze:1673222:1").ja)
            assertEquals("dictionary", sense("辞書", "wzj:93523:1").en)
            assertEquals("invent", sense("发明", "wjz:67143:1").en)

            val music = sense("モード", "jm:1134620:3")
            val stats = sense("モード", "jm:1134620:4")
            assertEquals(music.en, stats.en)
            assertTrue("music" in music.label && "调式" in music.zh)
            assertTrue("statistics" in stats.label && "众数" in stats.zh)
            assertFalse("酒" in sense("弱い", "jm:1324520:1").zh)
            assertTrue("不擅长" in sense("弱い", "jm:1324520:2").zh)
            assertTrue("酒味淡" in sense("弱い", "jm:1324520:3").zh)
        }
    }

    @Test fun overviewAndDetailsShowTranslationsWithoutSourceNames() {
        if (!BuildConfig.FULL_LEXICON) return
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val a = controller.get()
            a.findViewById<EditText>(R.id.query).setText("焼き芋")
            repeat(2) { pass ->
                a.waitFor("烤红薯")
                a.waitFor("焼き芋")
                a.waitFor("roasted sweet potato")
                val visible = texts(a.findViewById(R.id.content)).joinToString { it.text }
                for (provider in listOf("JMdict", "CC-CEDICT", "WordNet", "维基词典", "自编")) {
                    assertFalse(visible, provider in visible)
                }
                if (pass == 0) a.waitFor("全部 ").performClick()
            }
            assertNull(shadowOf(a).nextStartedActivity)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun missingLanguageSearchIsOptional() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val a = controller.get()
            a.findViewById<EditText>(R.id.query).setText("試験")
            a.showResults(Results(true, listOf(Sense("jm:1", "JMdict · noun", "", "", "exam", "", "試験", ""))))
            assertNull(shadowOf(a).nextStartedActivity)
            texts(a.findViewById(R.id.content)).first { it.text.startsWith("补查中文") }.performClick()
            val url = shadowOf(a).nextStartedActivity.data!!
            assertEquals("zh.wiktionary.org", url.host)
            assertEquals("試験", url.getQueryParameter("search"))
        } finally {
            controller.pause().stop().destroy()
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
                for (source in listOf("JMdict", "CC-CEDICT", "WordNet", "Jitendex", "greyindex", "CC BY-SA 4.0")) {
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

    @Test fun idiomsDisambiguationAndSourceLinks() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            for ((q, expected) in listOf("井底之蛙" to "井の中の蛙", "一石两鸟" to "一石二鳥",
                    "break the ice" to "場を和ませる", "自然语言处理" to "自然言語処理")) {
                val result = dict.find(q)
                assertTrue(q, result.exact && expected in result.senses.first().ja)
            }
            assertEquals("忙得不可开交", dict.find("猫の手も借りたい").senses.first().zh)
            assertEquals("小菜一碟", dict.find("a piece of cake!").senses.first().zh)
            assertEquals("小心", dict.find("小心").senses.first().zh)
            if (BuildConfig.FULL_LEXICON) {
                assertTrue(dict.find("手紙").senses.any { it.id.startsWith("wzj:") && "信" in it.zh })
                assertTrue(dict.find("手紙").senses.any { it.id.startsWith("wjz:") && "トイレット" in it.ja })
                assertTrue(dict.find("工作").senses.take(3).any { it.ja == "仕事" && it.id.startsWith("pick:") })
                assertTrue(dict.find("yǔ zhòu").senses.any { it.zh == "宇宙" })
            }
        }
        if (!BuildConfig.FULL_LEXICON) return
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            activity.findViewById<EditText>(R.id.query).setText("手紙")
            activity.waitFor("信、书信")
            activity.waitFor("全部 ").performClick()
            val link = activity.waitFor("原词条与贡献者")
            assertNull(shadowOf(activity).nextStartedActivity)
            link.performClick()
            val page = shadowOf(activity).nextStartedActivity.data!!
            assertTrue(page.host in setOf("zh.wiktionary.org", "ja.wiktionary.org"))
            assertEquals("手紙", page.lastPathSegment)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun commonUsageAndHomographsAreVisible() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            assertEquals("电话", dict.find("phone").senses.first().zh)
            assertEquals("妨碍", dict.find("邪魔").senses.first().zh)
            assertEquals("～か", dict.find("吗").senses.first().ja)
            assertEquals("装乖", dict.find("猫を被る").senses.first().zh)
            assertEquals(listOf("先生", "老师"), dict.find("先生").senses.take(2).map { it.zh })
            assertEquals(listOf("丈夫", "结实"), dict.find("丈夫").senses.take(2).map { it.zh })
        }
        fun entry(id: String, gloss: String) = Sense(id, "", "白", "", gloss, "", "", "")
        val combined = combine("白", listOf(Results(true, listOf(entry("cc:1", "surname Bai"),
            entry("cc:2", "white")))))
        assertEquals(listOf("white", "surname Bai"), combined.senses.map { it.en })
    }

    @Test fun dailyExpressionsAndCommonSensesSurvivePacking() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            for ((term, expected) in listOf(
                "等等" to listOf("等等"),
                "ファン" to listOf("粉丝", "风扇"),
                "パソコン" to listOf("个人电脑"),
                "cash" to listOf("现金"),
                "form" to listOf("表格", "形式", "形成"),
                "charge" to listOf("收费", "充电", "指控"),
                "free" to listOf("自由的", "免费的", "有空的"),
                "リース" to listOf("租赁", "花环"),
                "pick up" to listOf("接人", "捡起", "学会"),
                "行ってらっしゃい" to listOf("路上小心"),
                "お疲れ様でした" to listOf("辛苦了"),
                "お会計お願いします" to listOf("结账"),
                "call back" to listOf("回电话"),
                "食言" to listOf("食言"))) {
                val hit = dict.find(term)
                assertTrue(term, hit.exact)
                assertTrue(term, hit.senses.take(3).map { it.zh }.containsAll(expected))
            }
            assertTrue(dict.find("等等").senses.take(3).map { it.ja }.containsAll(
                listOf("ちょっと待って", "など")))
            if (BuildConfig.FULL_LEXICON) {
                assertTrue(dict.find("取り戻しました").senses.take(3).any { it.zh == "取回" })
                assertTrue(dict.find("見つけました").senses.take(3).any { it.zh == "发现" })
            }
        }
    }

    @Test fun reverseLookupKeepsArticleDirectionAndExactSourceFirst() {
        val original = Sense("wzj:1:3", "维基词典 · 日→中", "酒吧", "", "", "", "バー", "")
        val direct = Sense("wjz:2:1", "维基词典 · 中→日", "酒吧", "", "", "", "バー。", "")
        val hits = combine("酒吧", listOf(Results(true, listOf(original, direct)))).senses
        assertEquals(direct, hits[0])
        assertTrue(hits[1].label.startsWith("整词反查候选"))
        assertEquals(original.id, hits[1].id)
        val others = listOf(original, direct, direct.copy(id = "cc:123"), direct.copy(id = "wn:345"))
        val many = combine("酒吧", listOf(Results(true, others))).senses
        assertEquals(4, many.size)
        assertEquals(original.id, many.last().id)
        val featured = (1..3).map { direct.copy(id = "expr:$it") }
        val links = combine("酒吧", listOf(Results(true, featured + others))).senses
        assertEquals(featured, links.take(3))
        assertEquals(direct, links[3])
        assertEquals(original.id, links[4].id)
        assertFalse(original.isReverse("酒"))
        assertFalse(original.isReverse(normalize("バー")))
    }

    @Test fun searchFormsKeepTheLiteralQueryAndVerifyTheMatchOffline() {
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            for ((query, spelling, id) in listOf(
                Triple("GAKKOU", "がっこう", "school"), Triple("gakkō", "がっこう", "school"),
                Triple("konnichiwa", "こんにちは", "hello"), Triple("kōhī", "こーひー", "coffee"),
                Triple("taberu", "たべる", "eat"), Triple("图書館", "図書館", "library")
            )) {
                val hit = dict.find(query)
                assertFalse(query, hit.exact)
                assertEquals(query, spelling, hit.matchedForm)
                assertEquals(query, id, hit.senses.first().id)
                assertEquals(query, dict.find(spelling).senses, hit.senses)
            }
            val exact = dict.find("apple")
            assertTrue(exact.exact)
            assertNull(exact.matchedForm)
            assertTrue(exact.suggestions.isEmpty())
            for ((typo, expected) in listOf("applle" to "apple", "bnak" to "bank", "libary" to "library")) {
                val hit = dict.find(typo)
                assertFalse(hit.resolved)
                assertEquals(typo, expected, hit.suggestions.first())
            }
            assertTrue(dict.find("libr").suggestions.isEmpty())
            assertTrue(dict.find("zzzzzzzzzzzzzzzzzzzzzzzzzz").suggestions.isEmpty())
        }
    }

    @Test fun commonReadingsAndConjugationsPreserveTheOtherSenses() {
        if (!BuildConfig.FULL_LEXICON) return
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            val exact = dict.find("suki")
            assertTrue(exact.exact)
            assertEquals(listOf("すき"), exact.suggestions)
            val likes = dict.find("すき")
            assertEquals("好き", likes.senses.first().japaneseHead)
            assertTrue(likes.senses.any { it.japaneseHead == "隙" })
            for ((key, words) in listOf("はし" to listOf("橋", "箸", "端"), "かみ" to listOf("紙", "神", "髪"))) {
                val hit = dict.find(key)
                assertEquals(key, words, hit.meanings.summary(key).map { it.japaneseHead })
                assertTrue(hit.meanings.size > 3)
            }
            val reading = dict.find("yomimashita")
            assertEquals("よみました", reading.matchedForm)
            assertEquals("読む", reading.senses.first().japaneseHead)
            assertTrue(reading.senses.any { it.japaneseHead == "詠む" })
            assertEquals("遊ぶ", dict.find("遊んじゃった").baseForms.first())
            assertEquals("勉強", dict.find("勉强しました").baseForms.first())
        }
    }

    @Test fun selectingASpellingStartsANewLookupOnTheDevice() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            input.setText("applle")
            activity.waitFor("你想查的是")
            assertEquals("applle", input.text.toString())
            activity.waitFor("apple").performClick()
            activity.waitFor("苹果")
            assertEquals("apple", input.text.toString())
            input.setText("gakkou")
            activity.waitFor("罗马音 · がっこう")
            activity.waitFor("学校")
            assertEquals("gakkou", input.text.toString())
            assertNull(shadowOf(activity).nextStartedActivity)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun multilingualNamesDoNotReplaceInflectedWords() {
        if (!BuildConfig.FULL_LEXICON) return
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            for (root in listOf("flight", "coach", "tunnel")) {
                val hit = dict.find(if (root == "coach") "coaches" else root + "s")
                assertTrue(root, root in hit.baseForms)
                assertTrue(root, hit.senses.first().id.startsWith("wn:"))
                assertTrue(root, hit.senses.last().id.startsWith("wd:"))
            }
            for (key in listOf("五个", "加把劲", "shh", "すりゃ")) {
                val words = dict.find(key).senses
                assertTrue(key, words.first().id.startsWith("expr:n"))
                assertTrue(key, words.last().id.startsWith("wd:"))
            }
            val name = dict.find("byte order mark").senses.single()
            assertEquals("wd:Q1018724", name.id)
            assertEquals("名称对照", name.caption)
            assertTrue(name.complete)
            assertEquals(name, dict.find("位元組順序記號").senses.single())
            assertEquals(name, dict.find("バイト順マーク").senses.single())
        }
    }

    @Test fun fallbackRequiresAValidLemmaAndPartOfSpeech() {
        if (!BuildConfig.FULL_LEXICON) return
        LocalDictionary(RuntimeEnvironment.getApplication()).use { dict ->
            for ((word, lemma) in listOf("泳ぎませんでした" to "泳ぐ", "読みました" to "読む",
                    "遊んでいます" to "遊ぶ", "書いた" to "書く", "行っている" to "行く",
                    "勉強しました" to "勉強", "来ません" to "来る", "高くなかった" to "高い",
                    "食べていました" to "食べる", "見なかった" to "見る", "食べさせられました" to "食べる",
                    "読ませられなかった" to "読む", "高くありませんでした" to "高い",
                    "見れば" to "見る", "静かでした" to "静か")) {
                val hit = dict.find(word)
                assertTrue("$word -> " + hit.baseForms, lemma in hit.baseForms ||
                    hit.exact && hit.senses.any { lemma in it.ja })
            }
            for ((word, lemma) in listOf("photocopying" to "photocopy", "telephones" to "telephone",
                    "happier" to "happy", "recalculated" to "recalculate", "recomputed" to "recompute", "rollbacks" to "rollback", "stopped" to "stop")) {
                val hit = dict.find(word)
                assertTrue(word + hit.baseForms, lemma in hit.baseForms ||
                    hit.exact && hit.senses.any { lemma in it.en })
            }
            assertTrue(dict.find("xxxqzings").baseForms.isEmpty())
            assertTrue(dict.find("図書館ました").baseForms.isEmpty())
            assertTrue(dict.find("bank").baseForms.isEmpty())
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
            assertEquals(3, cards())
            activity.waitFor("全部 21").performClick()
            assertEquals(10, cards())
            activity.waitFor("显示更多义项").performClick()
            assertEquals(20, cards())
            activity.waitFor("显示更多义项").performClick()
            assertEquals(21, cards())
            assertFalse(texts(activity.findViewById(R.id.content)).any { it.text == "显示更多义项" })
            activity.waitFor("速览").performClick()
            assertEquals(3, cards())
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun previewUsesOnlyConfirmedDirections() {
        val japanese = Sense("wzj:1", "维基词典 · 日→中", "信件", "", "", "", "手紙", "")
        assertEquals(Language.JA to Language.ZH, japanese.direction("手紙"))
        assertNull(japanese.direction("信件"))
        assertNull(japanese.reverseCandidate().direction("手紙"))
        assertNull(japanese.copy(id = "wn:1").direction("手紙"))
        val jm = japanese.copy(id = "jm:1", ja = "手紙【てがみ】", zh = "", en = "letter")
        assertEquals(Language.JA to Language.EN, jm.direction("手紙"))
        assertNull(jm.direction("letter"))
        val cc = japanese.copy(id = "cc:1", zh = "图书馆／圖書館", ja = "", en = "library")
        assertEquals(Language.ZH to Language.EN, cc.direction("圖書館"))
        assertNull(cc.direction("library"))
        val water = Sense("water", "饮用水", "水", "shuǐ", "water", "", "水", "みず")
        assertNull(listOf(water).sharedHead("水"))
        assertEquals(Language.EN, listOf(water).sharedHead("water"))
        assertNull(listOf(water).sharedHead("みず"))
    }

    @Test fun alignedOverviewFoldsDuplicateTranslationsButPreservesDifferentMeanings() {
        val full = Sense("jm:1", "JMdict · noun (common) (futsuumeishi)", "烤红薯", "",
            "roasted sweet potato", "", "焼き芋、焼芋【やきいも】", "")
        val paraphrase = full.copy(id = "wzj:1", ja = "焼き芋", zh = "烤地瓜", en = "")
        assertEquals("名词", full.caption)
        assertEquals(listOf(full), listOf(full, paraphrase).overview("焼き芋"))
        val a = full.copy(zh = "银行", en = "bank", ja = "銀行【ぎんこう】")
        val b = full.copy(id = "cc:2", zh = "银行／銀行", en = "bank", ja = "")
        val c = full.copy(id = "jm:2", zh = "河岸", en = "bank", ja = "川岸【かわぎし】")
        assertEquals(listOf(a, c), listOf(a, b, c).overview("bank"))
        assertEquals(listOf(b), listOf(b).overview("银行"))
    }

    @Test fun previewOnlyPromotesACompleteHeadwordWhenAllThreeCardsAreIncomplete() {
        val bank = Sense("wze:1", "名", "银行", "", "bank", "", "", "")
        val first = (1..3).map { Meaning(bank.copy(id = "wze:$it")) }
        val full = bank.copy(id = "wn:1", en = "bank, depository", ja = "銀行")
        val ignored = listOf(full.copy(en = "riverbank"), full.copy(zh = "暂译"),
            full.copy(label = "整词反查候选 · 名"), full.copy(label = "名 · 罕"))
        val all = first + ignored.map { Meaning(it) }
        val originals = first.map { it.primary }
        assertEquals(originals, all.summary("bank"))
        val extended = all + Meaning(full)
        assertEquals(originals.take(2) + full, extended.summary("bank"))
        assertEquals(first, extended.take(3))
        assertEquals(originals, extended.summary("銀行"))
        val alreadyFull = listOf(Meaning(full)) + first + Meaning(full)
        assertEquals(listOf(full) + originals.take(2), alreadyFull.summary("bank"))
    }

    @Test fun duplicateGroupsPreserveAlternativesReadingsAndAmbiguity() {
        val bank = Sense("jm:1", "JMdict · 名", "银行", "", "bank", "", "銀行【ぎんこう】", "")
        val short = bank.copy(id = "cc:2", zh = "银行／銀行", ja = "")
        val same = bank.copy(id = "wtj:3", ja = "銀行", kana = "ぎんこう")
        val river = bank.copy(id = "jm:4", zh = "河岸", ja = "川岸")
        val third = bank.copy(id = "jm:5", zh = "倾斜", ja = "傾ける")
        val records = listOf(short, bank, same, river, third)
        val groups = records.groupMeanings()
        assertEquals(listOf(bank, river, third), groups.summary("bank"))
        assertEquals(setOf(same, short), groups.first().variants.toSet())
        assertEquals(2, listOf(short, short.copy(id = "cc:4")).groupMeanings().size)
        val english = short.copy(id = "wze:5", zh = "银行")
        assertEquals(1, listOf(short, english).groupMeanings().size)
        // Outside CC-CEDICT, a slash need not mark a traditional spelling.
        assertEquals(2, listOf(short, english.copy(zh = "银行／銀行")).groupMeanings().size)
        for (different in listOf(
            same.copy(label = "名 · 古"), same.copy(kana = "べつ"), same.copy(label = "动"), same.copy(zh = "银行（机构）"),
            same.copy(en = "Bank"), same.copy(label = "整词反查候选 · 名"), same.copy(id = "jm:6")
        )) assertEquals(2, listOf(bank, different).groupMeanings().size)
        val shared = bank.copy(id = "wn:7", ja = "バンク")
        assertEquals(3, listOf(short, bank, shared).groupMeanings().size)
        val diet = bank.copy(zh = "日本帝国议会", ja = "帝国議会", en = "Imperial Diet")
        val other = diet.copy(id = "wtj:9", zh = "神圣罗马帝国议会")
        assertEquals(2, listOf(diet, other).groupMeanings().size)
    }

    @Test fun completedIdiomsKeepTheirDefinitionAndShowBothTranslations() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val a = controller.get()
            val label = "维基词典 · 熟语 · 参考补译"
            val cn = Sense("wzz:1:1", label, "进退两难", "前进和后退都有困难",
                "caught in a dilemma", "", "進退窮まる", "")
            val jp = Sense("wjj:1:1", label, "逊色于", "", "to be inferior to", "",
                "引けを取る", "相手に劣る。")
            for ((key, sense) in listOf(cn.zh to cn, jp.ja to jp)) {
                a.showResults(Results(true, listOf(sense), matchedForm = key))
                val lines = texts(a.findViewById(R.id.content)).map { it.text.toString() }
                for (text in listOf(sense.en, sense.zh, sense.ja, sense.kana, sense.pinyin)) {
                    if (text.isNotEmpty() && text != key) assertEquals(text, 1, lines.count { text in it })
                }
            }
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun longPhraseReadingStartsOnItsOwnLine() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val a = controller.get()
            val phrase = Sense("expr:p021", "熟语 · 麻烦接连不断", "一波未平一波又起", "",
                "one trouble after another", "", "一難去ってまた一難", "いちなんさってまたいちなん")
            a.showResults(Results(true, listOf(phrase)))
            a.waitFor("一難去ってまた一難\nいちなんさってまたいちなん")
            a.waitFor("全部 1").performClick()
            a.waitFor("一難去ってまた一難\nいちなんさってまたいちなん")
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun fullViewCountsMeaningsAndCanExpandEveryOriginal() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val a = controller.get()
            val card = Sense("jm:1", "名词", "银行", "", "bank", "", "銀行【ぎんこう】", "")
            val variant = card.copy(id = "cc:2", zh = "银行／銀行", ja = "")
            a.showResults(Results(true, listOf(card, variant)))
            a.waitFor("全部 1").performClick()
            fun visible() = texts(a.findViewById(R.id.content)).any { it.text.contains("银行／銀行") }
            assertFalse(visible())
            a.waitFor("展开同义记录").performClick()
            assertTrue(visible())
            a.waitFor("收起同义记录").performClick()
            assertFalse(visible())
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun comparisonHasTwoReadingsAndOnlyAppearsForMatchingQueries() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            input.setText("手紙")
            activity.waitFor("信、书信")
            fun labels() = texts(activity.findViewById(R.id.content)).map { it.text.toString() }
            assertTrue(labels().containsAll(listOf("日语", "中文", "卫生纸", "手紙を書く → 写信")))
            assertFalse(labels().any { it.startsWith("01 ") })
            activity.waitFor("全部 ").performClick()
            assertTrue(labels().any { it.startsWith("01 ") })
            input.setText("丈夫")
            activity.waitFor("结实、健康")
            assertTrue("配偶中的男方" in labels())
            assertTrue(labels().none { "手紙" in it })
            input.setText("bank")
            activity.waitFor("河岸")
            assertEquals(1, labels().count { it.startsWith("bank") })
            assertTrue(labels().any { "贷款" in it })
            if (BuildConfig.FULL_LEXICON) {
                input.setText("猫に小判")
                activity.waitFor("把金币给猫")
                assertEquals(1, labels().count { it.startsWith("猫に小判") })
            }
            assertNull(shadowOf(activity).nextStartedActivity)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun allPairedExamplesAreSearchableAndOrderedBySpelling() {
        val ctx = RuntimeEnvironment.getApplication()
        val comparisons = ctx.resources.comparisons()
        assertEquals(if (BuildConfig.FULL_LEXICON) 26 else 12, comparisons.values.map { pair -> pair.map { it.word }.toSet() }.distinct().size)
        assertNull(comparisons["水"])
        LocalDictionary(ctx).use { dict ->
            comparisons.forEach { (key, pair) ->
                assertEquals(key, pair.first().word)
                assertTrue(key, dict.find(key).exact)
                assertEquals(setOf("日语", "中文"), pair.map { it.language }.toSet())
            }
        }
    }

    @Test fun fullLexiconOverviewKeepsNonEditorialMeaningsAndSearchDirection() {
        if (!BuildConfig.FULL_LEXICON) return
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val input = activity.findViewById<EditText>(R.id.query)
            input.setText("通り")
            activity.waitFor("街道")
            activity.waitFor("正如")
            input.setText("海豚")
            activity.waitFor("dolphin")
            activity.waitFor("日语")
            activity.waitFor("中文")
            input.setText("取り戻しました")
            activity.waitFor("可能的原形")
            activity.waitFor("取回")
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
            activity.waitFor("在线查词").performClick()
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
