package com.realitycheck.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.util.Log
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.FrameLayout
import android.widget.LinearLayout
import kotlin.concurrent.thread

/** "Reality Check" in the menu that appears when text is selected in any app. Runs only when the person asks. */
class TextCheckActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val text = intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT)?.toString().orEmpty()
        val ui = Ui(this)
        val sheet = ui.column(22).apply { background = ui.shape(Brand.TILE, 30); isClickable = true }
        val head = ui.row()
        val glyph = GlyphView(this, Glyphs.TEXT, TagView.INK).apply { ui.dp(13).let { setPadding(it, it, it, it) }; background = ui.shape(Brand.MUTED, 14) }
        head.addView(glyph, LinearLayout.LayoutParams(ui.dp(52), ui.dp(52)))
        val title = ui.text("Reading your selection", 20f, strong = true).apply { setPadding(ui.dp(14), 0, 0, 0) }
        head.addView(title, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        sheet.addView(head)
        val body = ui.text("", 15f, 0xFFC3CAD6.toInt()).apply { setLineSpacing(0f, 1.2f) }
        sheet.addView(body, ui.gap(16))
        sheet.addView(ui.button("Close", main = false) { finish() }, ui.gap(20))
        setContentView(FrameLayout(this).apply {
            setOnClickListener { finish() }
            fitsSystemWindows = true
            addView(sheet, FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT, Gravity.BOTTOM).apply { ui.dp(12).let { setMargins(it, it, it, it) } })
        })
        thread {
            val r = runCatching { Engine(this, Prefs(this)).scanText(text) }
                .onFailure { Log.w(Engine.TAG, "text scan failed: $it") }.getOrNull()
            Log.i(Engine.TAG, "text band=${r?.band} words=${r?.words}")
            val (name, note) = when {
                r == null -> "Laptop not connected" to "Text is only checked on your laptop. Connect it in ${Brand.NAME} and try again."
                r.band == null -> "Not checked" to (r.reason?.let { "$it." } ?: "This text cannot be judged.")
                r.band == Band.LIKELY_AI -> "Likely AI text" to "The wording matches text written by a language model."
                r.band == Band.UNVERIFIED -> "Cannot tell" to "This text has no clear signs either way."
                else -> "No AI signs found" to "AI text that a person has edited can still pass."
            }
            val warn = if (r?.band == null) "" else
                "\n\n${r.words} words read. A text check can be wrong about real people, so never use it alone to accuse someone."
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                title.text = name
                body.text = note + warn
                r?.band?.let { glyph.rows = it.glyph; glyph.background = ui.shape(it.color, 14) }
            }
        }
    }
}
