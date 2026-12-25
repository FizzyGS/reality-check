package com.realitycheck.app

import android.content.Context
import android.view.Gravity
import android.widget.LinearLayout

/** The label on a photo or video: a coloured pixel symbol, the verdict, and the score when there is something to doubt. */
class TagView(ctx: Context) : LinearLayout(ctx) {
    private val ui = Ui(ctx)
    private val symbol = GlyphView(ctx, Glyphs.WAIT, INK)
    private val label = ui.text("", 13f, WHITE, true)
    private val score = ui.text("", 13f, WHITE, true)
    private var shown = ""

    init {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(ui.dp(4), ui.dp(4), ui.dp(11), ui.dp(4))
        symbol.setPadding(ui.dp(5), ui.dp(5), ui.dp(5), ui.dp(5))
        addView(symbol, LayoutParams(ui.dp(23), ui.dp(23)))
        label.setPadding(ui.dp(7), 0, 0, 0)
        score.setPadding(ui.dp(6), 0, 0, 0)
        for (t in listOf(label, score)) { t.includeFontPadding = false; addView(t) }
        elevation = ui.dp(3).toFloat()
    }

    fun set(picture: Verdict?, video: Boolean, voice: Verdict? = null) {
        val spoken = voice != null && picture?.band?.hasAI != true
        val v = if (spoken) voice else picture
        // A low score next to "Unverified" on a video would read as "probably real", and that is never what it means.
        val percent = if (v != null && (v.band == Band.LIKELY_AI || v.band == Band.UNVERIFIED && !video)) percent(v) else ""
        val name = if (spoken) "Likely AI voice" else if (v == null) "Checking" else if (v.band == Band.KNOWN && video) "Known AI fake" else v.band.label
        if (shown == name + percent) return
        val newVerdict = !shown.startsWith(name)
        shown = name + percent
        val color = v?.band?.color ?: 0xFFAEB6C4.toInt()
        symbol.rows = if (spoken) Glyphs.VOICE else v?.band?.glyph ?: Glyphs.WAIT
        symbol.background = ui.shape(color, 12)
        label.text = name
        score.text = percent
        score.setTextColor(color)
        score.visibility = if (percent.isEmpty()) GONE else VISIBLE
        background = ui.shape(GLASS, 16, if (v?.band?.hasAI == true) color else 0x33FFFFFF)
        if (newVerdict) {
            symbol.scaleX = .4f
            symbol.scaleY = .4f
            symbol.animate().scaleX(1f).scaleY(1f).setDuration(220).start()
        }
    }

    companion object {
        const val INK = 0xFF0B0D11.toInt()
        const val WHITE = 0xFFFFFFFF.toInt()
        const val GLASS = 0xF00D0F13.toInt() // dark enough to read on any photo
        fun percent(v: Verdict) = "${(v.p * 100).toInt().coerceIn(1, 99)}%"
    }
}
