package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.text.Html
import android.text.method.LinkMovementMethod
import android.text.util.Linkify
import android.widget.TextView

/** Bundled credits, documentation and the original notices are available without a browser. */
internal fun Activity.showSources() {
    val privacyNotice = getString(R.string.privacy_notice)
    val dialog = AlertDialog.Builder(this).setTitle(R.string.sources)
    if (!BuildConfig.FULL_LEXICON) {
        dialog.setMessage("${getString(R.string.sample_about_header)}\n\n$privacyNotice")
            .setPositiveButton(R.string.close, null).show()
        return
    }
    val files = listOf(
        getString(R.string.source_item_credits) to "sources.txt",
        getString(R.string.source_item_cc) to "cc.txt",
        getString(R.string.source_item_edrdg) to "edrdg.html",
        getString(R.string.source_item_jmdict) to "jmproject.html",
        getString(R.string.source_item_pwn) to "pwn.txt",
        getString(R.string.source_item_cow) to "cow.txt",
        getString(R.string.source_item_wnja) to "wnja.txt",
        getString(R.string.source_item_privacy) to ""
    )
    dialog.setItems(files.map { it.first }.toTypedArray()) { _, index ->
        val (title, file) = files[index]
        val text: CharSequence = if (file.isEmpty()) {
            privacyNotice
        } else {
            val content = assets.open("licenses/$file").bufferedReader().use { it.readText() }
            if (file.endsWith(".html")) Html.fromHtml(content, Html.FROM_HTML_MODE_COMPACT) else content
        }
        val page = AlertDialog.Builder(this).setTitle(title).setMessage(text)
            .setPositiveButton(R.string.back_to_list) { _, _ -> showSources() }
            .setNegativeButton(R.string.close, null).show()
        page.findViewById<TextView>(android.R.id.message)?.apply {
            setTextIsSelectable(true)
            if (file == "sources.txt" || file.isEmpty()) {
                Linkify.addLinks(this, Linkify.WEB_URLS)
                movementMethod = LinkMovementMethod.getInstance()
            }
        }
    }.setNeutralButton(R.string.offline_update_title) { _, _ -> OfflineUpdate.options(this) }
        .setNegativeButton(R.string.close, null).show()
}
