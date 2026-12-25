package com.realitycheck.app

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.view.View
import android.view.animation.LinearInterpolator
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/** Symbols and digits drawn as pixels, 7 rows high. Each string is one row. The PC extension has the same set. */
object Glyphs {
    val CHECK = listOf(".......", "......#", ".....##", "#...##.", "##.##..", ".###...", "..#....")
    val ASK = listOf("..###..", ".##.##.", "....##.", "...##..", "...##..", ".......", "...##..")
    val ALERT = listOf("..###..", "..###..", "..###..", "..###..", ".......", "..###..", "..###..")
    val HALF = listOf("###.###", "###...#", "###.###", "###...#", "###.###", "###...#", "###.###")
    val VOICE = listOf("...#...", ".#.#...", ".#.#.#.", "##.#.##", ".#.#.#.", ".#.#...", "...#...")
    val PHONE = listOf("##.....", "###....", "##.....", ".##....", ".###.#.", "..#####", "....##.")
    val TEXT = listOf("#######", ".......", "#####..", ".......", "#######", ".......", "###....")
    val CHIP = listOf(".#.#.#.", "#######", ".#...#.", "##...##", ".#...#.", "#######", ".#.#.#.")
    val WAIT = listOf(".......", ".......", ".......", "#..#..#", ".......", ".......", ".......")

    private val DIGITS = listOf(
        listOf(".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
        listOf("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
        listOf(".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
        listOf("#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."),
        listOf("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
        listOf("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
        listOf("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
        listOf("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
        listOf(".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
        listOf(".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    )

    fun number(n: Int): List<String> = n.toString().map { DIGITS[it - '0'] }
        .reduce { a, b -> a.indices.map { a[it] + "." + b[it] } }
}

fun Canvas.pixels(rows: List<String>, left: Float, top: Float, cell: Float, paint: Paint) {
    val r = cell * 0.44f
    rows.forEachIndexed { y, row ->
        row.forEachIndexed { x, c ->
            if (c == '#') {
                val cx = left + (x + .5f) * cell
                val cy = top + (y + .5f) * cell
                drawRoundRect(cx - r, cy - r, cx + r, cy + r, r * .35f, r * .35f, paint)
            }
        }
    }
}

class GlyphView(ctx: Context, rows: List<String>, color: Int) : View(ctx) {
    var rows = rows
        set(v) { if (field !== v) { field = v; invalidate() } }
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { this.color = color }

    fun tint(c: Int) { if (paint.color != c) { paint.color = c; invalidate() } }

    override fun onDraw(c: Canvas) {
        val w = width - paddingLeft - paddingRight
        val h = height - paddingTop - paddingBottom
        val cell = min(w / rows[0].length.toFloat(), h / rows.size.toFloat())
        c.pixels(rows, paddingLeft + (w - cell * rows[0].length) / 2, paddingTop + (h - cell * rows.size) / 2, cell, paint)
    }
}

/** The big dial on the home screen: rings of pixels with a sweep that runs only while the radar really is on. */
class DialView(ctx: Context) : View(ctx) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var turn = 0f
    private var on = false
    private var count = 0
    private val anim = ValueAnimator.ofFloat(0f, 1f).apply {
        duration = 5200
        repeatCount = ValueAnimator.INFINITE
        interpolator = LinearInterpolator()
        addUpdateListener { turn = it.animatedValue as Float; invalidate() }
    }

    fun set(on: Boolean, count: Int) {
        this.on = on
        this.count = count
        if (on && ValueAnimator.areAnimatorsEnabled()) { if (!anim.isStarted) anim.start() } else anim.cancel()
        invalidate()
    }

    override fun onDetachedFromWindow() { anim.cancel(); super.onDetachedFromWindow() }

    override fun onDraw(c: Canvas) {
        val mid = width / 2f
        val cy = height / 2f
        val outer = min(mid, cy) * .96f
        val dot = outer * .021f
        for (ring in 0 until 4) {
            val radius = outer - ring * dot * 3.6f
            for (i in 0 until 60) {
                val at = i / 60f
                val behind = ((turn - at) % 1f + 1f) % 1f // how long ago the sweep passed this dot
                val glow = if (on) (1f - behind / .55f).coerceIn(0f, 1f) else 0f
                val a = 2 * PI * at - PI / 2
                val x = mid + radius * cos(a).toFloat()
                val y = cy + radius * sin(a).toFloat()
                paint.color = Brand.ACCENT
                paint.alpha = if (on) (38 + 217 * glow * (1f - ring * .2f)).toInt() else 0
                if (!on) { paint.color = Brand.MUTED; paint.alpha = 60 }
                c.drawRoundRect(x - dot, y - dot, x + dot, y + dot, dot * .35f, dot * .35f, paint)
            }
        }
        val rows = Glyphs.number(count.coerceIn(0, 9999))
        val cell = min(outer * .92f / rows[0].length, outer * .085f)
        paint.color = if (on) Brand.TEXT else Brand.MUTED
        paint.alpha = 255
        c.pixels(rows, mid - cell * rows[0].length / 2, cy - cell * 5.4f, cell, paint)
    }
}
