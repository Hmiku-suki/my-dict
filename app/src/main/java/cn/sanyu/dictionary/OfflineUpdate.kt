package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.widget.Toast
import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.security.cert.CertificateFactory
import java.util.concurrent.Executors

/** Never load a pack for a previous APK. Optional updates are local to this installation. */
internal object OfflineUpdate {
    const val REQUEST = 1041
    private val queue = Executors.newSingleThreadExecutor()
    private fun file(context: Context) =
        File(context.noBackupFilesDir, "updates/${BuildConfig.VERSION_CODE}.syd")

    fun open(context: Context, cache: Int): PackedLexicon? {
        val active = file(context)
        if (!active.isFile) return null
        return runCatching {
            val source = FileInputStream(active)
            try {
                PackedLexicon(source.channel, 0, source.channel.size(), cache, 64)
            } catch (error: Throwable) {
                source.close()
                throw error
            }
        }.getOrNull()
    }

    fun options(activity: Activity) {
        val choices = mutableListOf(activity.getString(R.string.offline_update_pick))
        if (file(activity).isFile) choices.add(activity.getString(R.string.offline_update_restore))
        AlertDialog.Builder(activity).setTitle(R.string.offline_update_title)
            .setItems(choices.toTypedArray()) { _, which ->
                if (which == 0) {
                    val pick = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                        type = "*/*"
                        addCategory(Intent.CATEGORY_OPENABLE)
                    }
                    try {
                        activity.startActivityForResult(pick, REQUEST)
                    } catch (_: android.content.ActivityNotFoundException) {
                        Toast.makeText(activity, R.string.offline_update_no_picker, Toast.LENGTH_SHORT).show()
                    }
                } else {
                    AlertDialog.Builder(activity).setMessage(R.string.offline_update_restore_confirm)
                        .setPositiveButton(R.string.offline_update_restore_action) { _, _ -> update(activity, null) }
                        .setNegativeButton(android.R.string.cancel, null).show()
                }
            }.setNegativeButton(android.R.string.cancel, null).show()
    }

    @Suppress("DEPRECATION")
    private fun install(context: Context, uri: Uri, active: File) {
        val signatures = context.packageManager.getPackageInfo(
            context.packageName, PackageManager.GET_SIGNATURES).signatures
        val cert = CertificateFactory.getInstance("X.509").generateCertificate(
            requireNotNull(signatures).single().toByteArray().inputStream())
        val digest = context.assets.open("manifest.json").bufferedReader().use {
            JSONObject(it.readText()).getJSONObject("sha256").getString("trilingual.syd")
        }.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        active.parentFile!!.mkdirs()
        val temp = File(active.parentFile, "pending.tmp")
        try {
            val apk = context.assets.openFd("trilingual.syd")
            ParcelFileDescriptor.AutoCloseInputStream(apk.parcelFileDescriptor).use { stream ->
                requireNotNull(context.contentResolver.openInputStream(uri)).use { patch ->
                    LexiconDelta.apply(patch, cert.publicKey, digest, stream.channel,
                        apk.startOffset, apk.length, temp)
                }
            }
            FileInputStream(temp).use { PackedLexicon(it.channel, 0, temp.length()).close() }
            check(temp.renameTo(active))
        } finally {
            temp.delete()
        }
    }

    fun update(activity: Activity, uri: Uri?) {
        if (!BuildConfig.FULL_LEXICON) return
        Toast.makeText(activity, R.string.offline_update_in_progress, Toast.LENGTH_SHORT).show()
        val context = activity.applicationContext
        queue.execute {
            val success = try {
                val active = file(context)
                if (uri == null) check(active.delete()) else install(context, uri, active)
                true
            } catch (_: Exception) {
                false
            }
            activity.runOnUiThread {
                val messageRes = when {
                    !success -> R.string.offline_update_failed
                    uri == null -> R.string.offline_update_restored
                    else -> R.string.offline_update_done
                }
                Toast.makeText(context, messageRes, Toast.LENGTH_LONG).show()
                if (success && !activity.isFinishing && !activity.isDestroyed) activity.recreate()
            }
        }
    }
}
