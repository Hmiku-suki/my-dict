package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.text.Html
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView

private const val PRIVACY_NOTICE = """本应用不申请网络权限，不需要账号，也不收集、存储或向任何第三方传输个人数据。

• 全部查词检索均在设备本地离线完成，查询记录不会上传或写入持久存储。
• 手动选择的「跟随系统 / 日间 / 夜间」外观偏好仅保存在本机应用私有目录。
• 仅当你主动点击「在线查词」「补查」或「原词条与贡献者」时，才会调用系统外部浏览器打开对应网页。

在线隐私政策：
https://github.com/Hmiku-suki/my-dict/blob/main/docs/privacy-policy.md"""

/** Bundled credits, documentation and the original notices are available without a browser. */
internal fun Activity.showSources() {
    val dialog = AlertDialog.Builder(this).setTitle(R.string.sources)
    if (!BuildConfig.FULL_LEXICON) {
        dialog.setMessage("开发示例版 · 内置基础义项和自编专题词卡。未载入第三方数据。\n\n$PRIVACY_NOTICE")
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
        "Japanese WordNet 2.1" to "wnja.txt",
        "隐私说明" to ""
    )
    dialog.setItems(files.map { it.first }.toTypedArray()) { _, index ->
        val (title, file) = files[index]
        val text: CharSequence = if (file.isEmpty()) {
            PRIVACY_NOTICE
        } else {
            val content = assets.open("licenses/$file").bufferedReader().use { it.readText() }
            if (file.endsWith(".html")) Html.fromHtml(content, Html.FROM_HTML_MODE_COMPACT) else content
        }
        val page = AlertDialog.Builder(this).setTitle(title).setMessage(text)
            .setPositiveButton("返回目录") { _, _ -> showSources() }
            .setNegativeButton("关闭", null).show()
        page.findViewById<TextView>(android.R.id.message)?.apply {
            setTextIsSelectable(true)
            if (file == "sources.txt" || file.isEmpty()) {
                Linkify.addLinks(this, Linkify.WEB_URLS)
                movementMethod = LinkMovementMethod.getInstance()
            }
        }
    }.setNeutralButton("离线更新词库") { _, _ -> OfflineUpdate.options(this) }
        .setNegativeButton("关闭", null).show()
}
