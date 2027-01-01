package cn.sanyu.dictionary

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.io.Closeable
import java.util.concurrent.Future
import java.util.concurrent.ScheduledThreadPoolExecutor

/** Called from the UI thread. Never retain a backlog of queries during a cold install. */
internal class SearchController(
    context: Context,
    private val display: (Result<Results>) -> Unit
) : Closeable {
    private val dictionary = LocalDictionary(context.applicationContext)
    private val worker = ScheduledThreadPoolExecutor(1).apply { removeOnCancelPolicy = true }
    private val main = Handler(Looper.getMainLooper())
    private var request: Future<*>? = null
    private var revision = 0L

    init {
        worker.execute {
            try {
                dictionary.prepare()
            } catch (e: Exception) {
                // A later lookup retries and can display the error alongside the online action.
                Log.w("LocalDictionary", "Dictionary preparation failed", e)
            }
        }
    }

    fun submit(text: String) {
        val ticket = ++revision
        request?.cancel(false)
        if (text.isBlank()) return
        request = worker.submit {
            // Prepare visible groups on the search worker, once per result.
            val result = runCatching { dictionary.find(text).also { it.meanings } }
            main.post { if (ticket == revision) display(result) }
        }
    }

    override fun close() {
        revision++
        request?.cancel(false)
        main.removeCallbacksAndMessages(null)
        worker.execute { dictionary.close() }
        worker.shutdown()
    }
}
