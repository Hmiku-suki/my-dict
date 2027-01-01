package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.text.Html
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView

/** Bundled credits, documentation and the original notices are available without a browser. */
internal fun Activity.showSources() {
    val dialog = AlertDialog.Builder(this).setTitle(R.string.sources)
    if (!BuildConfig.FULL_LEXICON) {
        dialog.setMessage("开发示例版 · 内置基础义项和自编专题词卡。未载入第三方数据。")
            .setPositiveButton("关闭", null).show()
        return
    }
    val files = listOf(
        "数据来源、署名和改动说明" to "sources.txt",
        "CC BY-SA 4.0 许可全文" to "cc.txt",
        "EDRDG 许可与更新要求" to "edrdg.html",
        "JMdict 项目文档" to "jmproject.html",
        "Princeton WordNet 3.0" to "pwn.txt",
        "Chinese Open Wordnet 1.1" to "cow.txt",
        "Japanese WordNet 2.1" to "wnja.txt"
    )
    dialog.setItems(files.map { it.first }.toTypedArray()) { _, index ->
        val (title, file) = files[index]
        val content = assets.open("licenses/$file").bufferedReader().use { it.readText() }
        val text = if (file.endsWith(".html")) {
            Html.fromHtml(content, Html.FROM_HTML_MODE_COMPACT)
        } else content
        val page = AlertDialog.Builder(this).setTitle(title).setMessage(text)
            .setPositiveButton("返回目录") { _, _ -> showSources() }
            .setNegativeButton("关闭", null).show()
        page.findViewById<TextView>(android.R.id.message)?.apply {
            setTextIsSelectable(true)
            if (file == "sources.txt") {
                Linkify.addLinks(this, Linkify.WEB_URLS)
                movementMethod = LinkMovementMethod.getInstance()
            }
        }
    }.setNeutralButton("离线更新词库") { _, _ -> OfflineUpdate.options(this) }
        .setNegativeButton("关闭", null).show()
}
