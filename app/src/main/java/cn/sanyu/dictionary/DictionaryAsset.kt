package cn.sanyu.dictionary

import android.content.Context
import android.os.ParcelFileDescriptor
import java.io.File

internal object DictionaryAsset {
    private val previousCopy = Regex("dictionary-(?:[0-9]{13}|[0-9a-f]{64})\\.db")

    fun open(context: Context, name: String, cacheBytes: Int): PackedLexicon {
        if (name == "trilingual.syd") OfflineUpdate.open(context, cacheBytes)?.let { return it }
        val asset = context.assets.openFd(name)
        // Read the raw APK descriptor. Apply the ZIP entry offset exactly once in PackedLexicon.
        val stream = ParcelFileDescriptor.AutoCloseInputStream(asset.parcelFileDescriptor)
        return try {
            val lexicon = PackedLexicon(stream.channel, asset.startOffset, asset.length, cacheBytes,
                prefixWindow = if (name == "trilingual.syd") 64 else 5)
            // Only the generated copies from v0.1/v0.2 can be removed on upgrade.
            if (name == "dictionary.syd" || name == "trilingual.syd") {
                File(context.noBackupFilesDir, "lexicon").listFiles()?.forEach {
                    if (it.isFile && previousCopy.matches(it.name)) it.delete()
                }
            }
            lexicon
        } catch (failure: Throwable) {
            stream.close()
            throw failure
        }
    }
}
