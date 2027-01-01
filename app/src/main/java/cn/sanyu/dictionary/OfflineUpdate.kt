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
        val choices = mutableListOf("选择离线增量包（.sydp）")
        if (file(activity).isFile) choices.add("还原内置词库")
        AlertDialog.Builder(activity).setTitle("离线更新词库")
            .setItems(choices.toTypedArray()) { _, which ->
                if (which == 0) {
                    val pick = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                        type = "*/*"
                        addCategory(Intent.CATEGORY_OPENABLE)
                    }
                    try {
                        activity.startActivityForResult(pick, REQUEST)
                    } catch (_: android.content.ActivityNotFoundException) {
                        Toast.makeText(activity, "没有可用的文件选择器", Toast.LENGTH_SHORT).show()
                    }
                } else {
                    AlertDialog.Builder(activity).setMessage("删除导入的增量更新，恢复本版本内置词库？")
                        .setPositiveButton("还原") { _, _ -> update(activity, null) }
                        .setNegativeButton("取消", null).show()
                }
            }.setNegativeButton("取消", null).show()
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
        Toast.makeText(activity, "正在更新词库…", Toast.LENGTH_SHORT).show()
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
                val message = when {
                    !success -> "更新失败，原词库仍可用。请检查文件、版本和可用空间。"
                    uri == null -> "已还原内置词库"
                    else -> "词库已更新"
                }
                Toast.makeText(context, message, Toast.LENGTH_LONG).show()
                if (success && !activity.isFinishing && !activity.isDestroyed) activity.recreate()
            }
        }
    }
}
