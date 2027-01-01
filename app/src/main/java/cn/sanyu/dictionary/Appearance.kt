package cn.sanyu.dictionary

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.res.Configuration
import android.widget.ImageButton

// Only override the night bits on this Activity. Android still controls locale, density and font scale.
private const val MODE = "night_mode"
private val modes = intArrayOf(Configuration.UI_MODE_NIGHT_UNDEFINED,
    Configuration.UI_MODE_NIGHT_NO, Configuration.UI_MODE_NIGHT_YES)

private fun Context.appearancePreferences() = getSharedPreferences("appearance", Context.MODE_PRIVATE)

internal fun Context.nightOverride(): Configuration? {
    val mode = appearancePreferences().getInt(MODE, Configuration.UI_MODE_NIGHT_UNDEFINED)
    if (mode == Configuration.UI_MODE_NIGHT_UNDEFINED || mode !in modes) return null
    return Configuration().apply { uiMode = mode }
}

internal fun Activity.setupAppearance() {
    val night = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
    val button = findViewById<ImageButton>(R.id.appearance)
    button.setImageResource(if (night == Configuration.UI_MODE_NIGHT_YES) R.drawable.ic_sun else R.drawable.ic_moon)
    button.setOnClickListener {
        val preferences = appearancePreferences()
        val checked = modes.indexOf(preferences.getInt(MODE, 0)).coerceAtLeast(0)
        AlertDialog.Builder(this)
            .setTitle(R.string.appearance)
            .setSingleChoiceItems(R.array.appearance_choices, checked) { dialog, index ->
                dialog.dismiss()
                if (index != checked) {
                    preferences.edit().putInt(MODE, modes[index]).apply()
                    recreate()
                }
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }
}
