package cn.sanyu.dictionary

import android.app.Activity
import android.app.Instrumentation
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.provider.Settings
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.widget.EditText
import android.widget.TextView
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Debug test APK only. Measures until results are ready for draw, not physical display latency. */
class OfflineProbe : Instrumentation() {
    override fun onCreate(arguments: Bundle?) {
        super.onCreate(arguments)
        start()
    }

    override fun onStart() {
        val report = Bundle()
        var screen: Activity? = null
        val outcome = try {
            check(BuildConfig.FULL_LEXICON) { "Rebuild with -PfullLexicon=true" }
            check(Settings.Global.getInt(targetContext.contentResolver, Settings.Global.AIRPLANE_MODE_ON, 0) == 1) {
                "Enable airplane mode first"
            }
            val start = SystemClock.elapsedRealtimeNanos()
            val activity = startActivitySync(Intent(targetContext, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            screen = activity
            lookup(activity, "海豚", "dolphin")
            report.putLong("launch_first_us", (SystemClock.elapsedRealtimeNanos() - start) / 1000)
            val cases = listOf("焼き芋" to "烤红薯", "烤红薯" to "焼き芋", "手紙" to "信", "邪魔" to "妨碍", "bank" to "河岸",
                "猫の手も借りたい" to "忙得不可开交", "吗" to "～か", "phone" to "电话",
                "大丈夫" to "没事", "break the ice" to "打破僵局", "井底之蛙" to "井の中の蛙",
                "yǔ zhòu" to "宇宙")
            val times = List(100) { index ->
                val (query, text) = cases[index % cases.size]
                lookup(activity, query, text)
            }.sorted()
            report.putLong("repeated_p95_us", times[94])
            Activity.RESULT_OK
        } catch (e: Exception) {
            report.putString("error", e.toString())
            Activity.RESULT_CANCELED
        } finally {
            runOnMainSync { screen?.finish() }
        }
        finish(outcome, report)
    }

    private fun hasText(view: View, value: String): Boolean = when (view) {
        is TextView -> value in view.text.toString()
        is ViewGroup -> (0 until view.childCount).any { hasText(view.getChildAt(it), value) }
        else -> false
    }

    private fun lookup(activity: Activity, query: String, expected: String): Long {
        val ready = CountDownLatch(1)
        var micros = 0L
        runOnMainSync {
            val input = activity.findViewById<EditText>(R.id.query)
            val content = activity.findViewById<ViewGroup>(R.id.content)
            val before = SystemClock.elapsedRealtimeNanos()
            input.setText(query) // The app clears the previous result synchronously.
            content.viewTreeObserver.addOnPreDrawListener(object : ViewTreeObserver.OnPreDrawListener {
                override fun onPreDraw(): Boolean {
                    if (hasText(content, expected)) {
                        content.viewTreeObserver.removeOnPreDrawListener(this)
                        micros = (SystemClock.elapsedRealtimeNanos() - before) / 1000
                        ready.countDown()
                    }
                    return true
                }
            })
        }
        check(ready.await(10, TimeUnit.SECONDS)) { "No visible card for $query matching $expected" }
        return micros
    }
}
