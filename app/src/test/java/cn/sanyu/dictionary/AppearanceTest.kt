package cn.sanyu.dictionary

import android.app.AlertDialog
import android.content.res.Configuration
import android.os.Looper
import android.view.View
import android.widget.EditText
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadows.ShadowAlertDialog

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], qualifiers = "zh")
class AppearanceTest {
    @Test @Config(qualifiers = "zh-night")
    fun systemNightAndManualDay() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            assertEquals(0xff101817.toInt(), activity.getColor(R.color.canvas))
            activity.findViewById<View>(R.id.appearance).performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            assertEquals(0, dialog.listView.checkedItemPosition)
            dialog.listView.performItemClick(null, 1, 1L)
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals(0xfff5f7f4.toInt(), controller.get().getColor(R.color.canvas))
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test @Config(qualifiers = "zh-notnight")
    fun manualNightSurvivesRelaunchAndCanFollowSystemAgain() {
        val app = RuntimeEnvironment.getApplication()
        assertNull(app.nightOverride())
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            activity.findViewById<EditText>(R.id.query).setText("手紙")
            activity.findViewById<View>(R.id.appearance).performClick()
            ShadowAlertDialog.getLatestAlertDialog().listView.performItemClick(null, 2, 2L)
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals(Configuration.UI_MODE_NIGHT_YES, app.nightOverride()?.uiMode)
            val recreated = controller.get()
            assertEquals("手紙", recreated.findViewById<EditText>(R.id.query).text.toString())
            assertEquals(0xff101817.toInt(), recreated.getColor(R.color.canvas))
        } finally {
            controller.pause().stop().destroy()
        }
        val next = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = next.get()
            val input = activity.findViewById<EditText>(R.id.query)
            assertEquals(0xffdfeae6.toInt(), input.currentTextColor)
            assertTrue(input.text.isEmpty())
            activity.findViewById<View>(R.id.appearance).performClick()
            val dialog: AlertDialog = ShadowAlertDialog.getLatestAlertDialog()
            assertEquals(2, dialog.listView.checkedItemPosition)
            dialog.listView.performItemClick(null, 0, 0L)
            shadowOf(Looper.getMainLooper()).idle()
            assertNull(app.nightOverride())
            assertEquals(0xfff5f7f4.toInt(), next.get().getColor(R.color.canvas))
        } finally {
            next.pause().stop().destroy()
        }
    }

    @Test fun edgeToEdgeInsetsPadRootLayout() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            val root = activity.findViewById<View>(R.id.root)
            val insets = android.view.WindowInsets.Builder()
                .setInsets(android.view.WindowInsets.Type.statusBars(), android.graphics.Insets.of(0, 48, 0, 0))
                .setInsets(android.view.WindowInsets.Type.navigationBars(), android.graphics.Insets.of(0, 0, 0, 64))
                .build()
            root.dispatchApplyWindowInsets(insets)
            assertEquals(48, root.paddingTop)
            assertEquals(64, root.paddingBottom)
        } finally {
            controller.pause().stop().destroy()
        }
    }

    @Test fun privacyNoticeIsAvailableOfflineInAboutDialog() {
        val controller = Robolectric.buildActivity(MainActivity::class.java).setup()
        try {
            val activity = controller.get()
            activity.findViewById<View>(R.id.sources).performClick()
            val dialog = ShadowAlertDialog.getLatestAlertDialog()
            if (BuildConfig.FULL_LEXICON) {
                val count = dialog.listView.adapter.count
                shadowOf(dialog).clickOnItem(count - 1)
                val page = ShadowAlertDialog.getLatestAlertDialog()
                val text = page.findViewById<android.widget.TextView>(android.R.id.message).text.toString()
                assertTrue(text.contains("不申请网络权限"))
                assertTrue(text.contains("privacy-policy.md"))
            } else {
                val text = dialog.findViewById<android.widget.TextView>(android.R.id.message).text.toString()
                assertTrue(text.contains("不申请网络权限"))
            }
        } finally {
            controller.pause().stop().destroy()
        }
    }
}
