package com.realitycheck.app

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.roundToInt

/** The few building blocks every screen shares, so they all look alike. */
class Ui(private val ctx: Context) {
    private val d = ctx.resources.displayMetrics.density
    fun dp(v: Number) = (v.toFloat() * d).roundToInt()

    fun text(s: String, size: Float, color: Int = Brand.TEXT, strong: Boolean = false) = TextView(ctx).apply {
        text = s
        textSize = size
        setTextColor(color)
        if (strong) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    }

    fun shape(color: Int, radius: Int, line: Int = 0) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radius).toFloat()
        if (line != 0) setStroke(dp(1), line)
    }

    fun tappable(v: View, color: Int, radius: Int, tap: () -> Unit) {
        v.background = RippleDrawable(ColorStateList.valueOf(0x33FFFFFF), shape(color, radius), null)
        v.setOnClickListener { tap() }
    }

    fun button(s: String, main: Boolean = true, tap: () -> Unit) =
        text(s, 16f, if (main) Brand.ON_ACCENT else Brand.TEXT, true).apply {
            gravity = Gravity.CENTER
            minHeight = dp(52)
            setPadding(dp(20), dp(14), dp(20), dp(14))
            tappable(this, if (main) Brand.ACCENT else SOFT, 26, tap)
        }

    fun column(pad: Int = 0) = LinearLayout(ctx).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(pad), dp(pad), dp(pad), dp(pad))
    }

    fun row() = LinearLayout(ctx).apply { gravity = Gravity.CENTER_VERTICAL }

    fun gap(top: Int) = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        .apply { topMargin = dp(top) }

    companion object { const val SOFT = 0x1FFFFFFF }
}

/** Puts children next to each other and starts a new line when one is full. */
class FlowLayout(ctx: Context, private val space: Int) : ViewGroup(ctx) {
    private fun arrange(width: Int, place: Boolean): Int {
        var x = 0
        var y = 0
        var line = 0
        for (i in 0 until childCount) {
            val v = getChildAt(i)
            if (x > 0 && x + v.measuredWidth > width) { x = 0; y += line + space; line = 0 }
            if (place) v.layout(x, y, x + v.measuredWidth, y + v.measuredHeight)
            x += v.measuredWidth + space
            line = maxOf(line, v.measuredHeight)
        }
        return y + line
    }

    override fun onMeasure(w: Int, h: Int) {
        val width = MeasureSpec.getSize(w)
        val free = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
        for (i in 0 until childCount) getChildAt(i).measure(MeasureSpec.makeMeasureSpec(width, MeasureSpec.AT_MOST), free)
        setMeasuredDimension(width, arrange(width, false))
    }

    override fun onLayout(c: Boolean, l: Int, t: Int, r: Int, b: Int) { arrange(r - l, true) }
}
