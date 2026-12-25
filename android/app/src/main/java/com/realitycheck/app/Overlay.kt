package com.realitycheck.app

import android.accessibilityservice.AccessibilityService
import android.animation.LayoutTransition
import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Outline
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.ViewOutlineProvider
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.roundToInt

/** [always]: shown even when only AI gets a tag. */
class Badge(val id: Int, val rect: Rect, val verdict: Verdict?, val video: Boolean, val voice: Verdict? = null, val always: Boolean = false)

/** What is known about the TikTok video in front, one line for each kind of evidence, strongest first. */
data class Evidence(val id: Int, val verdict: Verdict?, val declared: String, val known: String, val scanned: String, val deep: String, val canDeep: Boolean)

/** Everything drawn on top of other apps: the pill, the alert and the badges. Call from the main thread only. */
class Overlay(private val ctx: AccessibilityService, private val prefs: Prefs, private val onPause: () -> Unit, private val onStopCall: () -> Unit,
    private val onDeep: (Int) -> Unit) {
    private val wm = ctx.getSystemService(WindowManager::class.java)
    private val d = ctx.resources.displayMetrics.density
    private fun dp(v: Number) = (v.toFloat() * d).roundToInt()

    // Badges: one full-screen layer that never takes touches.
    private val badgeLayer = FrameLayout(ctx)
    private val badges = HashMap<Int, TagView>()

    // Pill: a small window at the top that grows into the alert.
    private val pulse = PulseView(ctx)
    private val ring = GlyphView(ctx, Glyphs.CHECK, Brand.ACCENT)
    private val alertGlyph = GlyphView(ctx, Glyphs.VOICE, TagView.INK)
    private val title = text(17f, Color.WHITE, true)
    private val body = text(13.5f, 0xFFC3CAD6.toInt(), false)
    private val thumb = ImageView(ctx)
    private val button = text(14f, Color.WHITE, true)
    private val idleText = text(11.5f, Color.WHITE, true)
    private val restText = text(11.5f, Color.WHITE, true) // the words right of a front camera that sits inside the pill
    private val gap = View(ctx)
    private val alertRow = LinearLayout(ctx)
    private val pillBg = GradientDrawable()
    private val pill = LinearLayout(ctx)
    private val facts = LinearLayout(ctx) // the evidence card: a name and a line for each kind of evidence
    private val factLines = ArrayList<TextView>()
    private val deepButton = text(14f, Brand.ON_ACCENT, true)
    private var evidence: Evidence? = null
    private var inFeed = false
    private var agreeing = false
    private var flashing = false
    /** The card covers part of the video, so no picture is taken while it is open. */
    @Volatile var cardOpen = false
        private set
    private var alert: Verdict? = null
    private var details = false
    private val collapse = Runnable { idle() }
    private var shown = false

    init {
        pill.orientation = LinearLayout.VERTICAL
        pill.background = pillBg
        pill.elevation = dp(6).toFloat()
        pill.layoutTransition = LayoutTransition().apply { enableTransitionType(LayoutTransition.CHANGING); setDuration(180) }

        val top = LinearLayout(ctx).apply { gravity = Gravity.CENTER_VERTICAL }
        top.addView(pulse, LinearLayout.LayoutParams(dp(20), dp(16)))
        top.addView(idleText, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        top.addView(gap, LinearLayout.LayoutParams(0, 1))
        top.addView(restText, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        top.addView(ring, LinearLayout.LayoutParams(dp(14), dp(14)))
        for (t in listOf(idleText, restText)) { t.gravity = Gravity.CENTER; t.maxLines = 1 }
        pill.addView(top, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        alertRow.gravity = Gravity.CENTER_VERTICAL
        thumb.scaleType = ImageView.ScaleType.CENTER_CROP
        thumb.clipToOutline = true
        thumb.outlineProvider = object : ViewOutlineProvider() {
            override fun getOutline(v: View, o: Outline) = o.setRoundRect(0, 0, v.width, v.height, dp(14).toFloat())
        }
        alertRow.addView(thumb, LinearLayout.LayoutParams(dp(56), dp(56)))
        alertGlyph.setPadding(dp(13), dp(13), dp(13), dp(13))
        alertRow.addView(alertGlyph, LinearLayout.LayoutParams(dp(56), dp(56)))
        val words = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0) }
        words.addView(title)
        words.addView(body)
        alertRow.addView(words, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        pill.addView(alertRow, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) })

        facts.orientation = LinearLayout.VERTICAL
        for (name in listOf("Declared", "Known", "Scanned", "Deep check")) {
            val row = LinearLayout(ctx)
            row.addView(text(13f, Brand.MUTED, true).apply { text = name }, LinearLayout.LayoutParams(dp(88), WRAP_CONTENT))
            factLines.add(text(13.5f, Color.WHITE, false))
            row.addView(factLines.last(), LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            facts.addView(row, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(9) })
        }
        pill.addView(facts, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(4) })
        deepButton.gravity = Gravity.CENTER
        deepButton.setPadding(0, dp(12), 0, dp(12))
        deepButton.background = GradientDrawable().apply { cornerRadius = dp(22).toFloat(); setColor(Brand.ACCENT) }
        deepButton.setOnClickListener {
            val e = evidence ?: return@setOnClickListener
            if (!prefs.deepAgreed && !agreeing) { agreeing = true; fillCard(); return@setOnClickListener }
            prefs.deepAgreed = true
            agreeing = false
            onDeep(e.id)
            fillCard()
        }
        pill.addView(deepButton, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(14) })

        button.gravity = Gravity.CENTER
        button.setPadding(0, dp(12), 0, dp(12))
        button.background = GradientDrawable().apply { cornerRadius = dp(22).toFloat(); setColor(0x24FFFFFF) }
        button.setOnClickListener {
            if (callCard) { idle(); onStopCall() } else if (agreeing) { agreeing = false; fillCard() } else if (details || cardOpen) idle() else inspect()
        }
        pill.setOnClickListener {
            if (alert != null) { if (!details) inspect() } else if (callNote != null) { if (callCard) idle() else showCall() }
            else if (evidence != null && !cardOpen) showCard()
        }
        pill.addView(button, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(12) })
        pill.setOnLongClickListener { onPause(); true }
    }

    private fun text(size: Float, color: Int, bold: Boolean) = TextView(ctx).apply {
        textSize = size
        setTextColor(color)
        if (bold) typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
    }

    private fun params(w: Int, h: Int, touch: Boolean) = WindowManager.LayoutParams(
        w, h, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
            WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or
            (if (touch) WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL else WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE),
        PixelFormat.TRANSLUCENT,
    ).apply {
        gravity = Gravity.TOP or (if (touch) Gravity.CENTER_HORIZONTAL else Gravity.START)
        layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        setFitInsetsTypes(0)
    }

    /** The front camera's hole or notch at the top edge, in screen pixels, or null. */
    private fun camera(): Rect? {
        @Suppress("DEPRECATION") val top = wm.defaultDisplay.cutout?.boundingRectTop
        if (top != null && !top.isEmpty) return top
        // The Honor 50 has its camera in the middle. This keeps the pill clear of it even if the phone does not report the hole.
        val m = ctx.resources.displayMetrics
        return if (Build.MODEL.startsWith("NTH-") && m.heightPixels > m.widthPixels) Rect(m.widthPixels / 2 - dp(14), 0, m.widthPixels / 2 + dp(14), dp(34)) else null
    }

    /** Writes [s] in the top line of the pill. With a camera in the middle the words go left and right of it; with any other notch the pill sits below. */
    private fun line(s: String) {
        val screen = ctx.resources.displayMetrics.widthPixels
        val width = (pill.layoutParams as? WindowManager.LayoutParams)?.width ?: dp(230)
        val hole = camera()?.takeIf { it.right > (screen - width) / 2 && it.left < (screen + width) / 2 }
        val off = hole?.let { kotlin.math.abs(it.centerX() - screen / 2) } ?: 0
        val around = hole != null && hole.width() <= dp(60) && off <= dp(12)
        moveTo(if (hole != null && !around) hole.bottom + dp(4) else dp(4))

        gap.visibility = if (around) View.VISIBLE else View.GONE
        restText.visibility = gap.visibility
        // The heartbeat is wider than the sign on the right. The same width on both sides keeps the gap on the camera.
        ring.layoutParams = (ring.layoutParams as LinearLayout.LayoutParams).apply { marginStart = if (around) dp(6) else 0 }
        idleText.textSize = 11.5f
        if (hole == null || !around) { idleText.text = s; return }

        // "Active" does not fit next to a camera. The heartbeat and the tick already say it.
        val t = if (s.startsWith(Brand.NAME)) Brand.NAME else s
        val dot = t.indexOf(" · ")
        val space = t.indices.filter { t[it] == ' ' }.minByOrNull { kotlin.math.abs(it - t.length / 2) } ?: t.length
        val left = if (dot > 0) t.substring(0, dot) else t.substring(0, space)
        val right = if (dot > 0) t.substring(dot + 3) else t.substring(space).trim()
        idleText.text = left
        restText.text = right
        val free = hole.width() + 2 * off + dp(6)
        gap.layoutParams = gap.layoutParams.apply { this.width = free }
        val side = (width - free) / 2 - dp(12) - dp(20) - dp(2)
        val widest = maxOf(idleText.paint.measureText(left), idleText.paint.measureText(right))
        val size = 11.5f * minOf(1f, side / widest)
        idleText.textSize = size
        restText.textSize = size
    }

    private fun moveTo(y: Int) {
        tagTop = y + dp(42) // no tag may sit under the pill
        val p = pill.layoutParams as? WindowManager.LayoutParams ?: return
        if (p.y == y) return
        p.y = y
        if (shown) wm.updateViewLayout(pill, p)
    }

    private var tagTop = dp(46)

    fun show() {
        if (shown) return
        shown = true
        wm.addView(badgeLayer, params(MATCH_PARENT, MATCH_PARENT, false))
        wm.addView(pill, params(dp(230), WRAP_CONTENT, true).apply { y = dp(4) })
        idle()
    }

    fun hide() {
        if (!shown) return
        shown = false
        pill.removeCallbacks(collapse)
        pulse.stop()
        badges.clear()
        badgeLayer.removeAllViews()
        wm.removeView(badgeLayer)
        wm.removeView(pill)
    }

    private fun idle() {
        alert = null
        details = false
        callCard = false
        cardOpen = false
        agreeing = false
        flashing = false
        pill.removeCallbacks(collapse)
        if (!shown) return
        pill.visibility = if (prefs.keepPill || callNote != null || idleNote != null) View.VISIBLE else View.GONE
        alertRow.visibility = View.GONE
        button.visibility = View.GONE
        facts.visibility = View.GONE
        deepButton.visibility = View.GONE
        resizePill(dp(if (callNote == null && idleNote == null) 230 else 270))
        line(callNote ?: idleNote ?: "${Brand.NAME} · Active")
        idleText.setTextColor(Color.WHITE)
        ring.visibility = View.VISIBLE
        // Over a TikTok video a tick would read as "this one is real", so there the sign shows what was found.
        val warn = callNote == null && idleNote != null
        val seen = if (callNote == null && !warn) evidence else null
        ring.tint(if (warn) Brand.UNSURE else if (seen != null) seen.verdict?.band?.color ?: Brand.MUTED else if (inFeed) Brand.MUTED else Brand.ACCENT)
        ring.rows = if (callNote != null) Glyphs.PHONE else if (warn) Glyphs.ALERT else if (seen != null) seen.verdict?.band?.glyph ?: Glyphs.WAIT else if (inFeed) Glyphs.WAIT else Glyphs.CHECK
        pulse.start(Brand.ACCENT)
        pill.setPadding(dp(12), dp(7), dp(12), dp(7))
        pillBg.setColor(PILL)
        pillBg.cornerRadius = dp(22).toFloat()
        pillBg.setStroke(dp(1.5f), if (warn) Brand.UNSURE else Brand.ACCENT)
    }

    // --- the evidence card for the TikTok video in front ---

    /** True while TikTok is in front: there the pill never shows a tick, also not when no video was found. */
    fun feed(on: Boolean) {
        if (on == inFeed) return
        inFeed = on
        if (shown && evidence == null && alert == null && !callCard && !flashing) idle()
    }

    /** Keeps the card and the sign in the pill up to date. Null when no TikTok video is in front. */
    fun evidence(e: Evidence?) {
        if (e == evidence) return
        val other = e?.id != evidence?.id
        evidence = e
        if (alert != null || callCard) return
        if (cardOpen && !other) fillCard() else if (!flashing || other) idle()
    }

    private fun showCard() {
        cardOpen = true
        thumb.visibility = View.GONE
        alertGlyph.visibility = View.VISIBLE
        fillCard()
        open()
    }

    private fun fillCard() {
        val e = evidence ?: return
        val band = e.verdict?.band
        paint(band?.color ?: Brand.MUTED, band?.glyph ?: Glyphs.WAIT)
        ring.visibility = View.INVISIBLE
        title.text = if (agreeing) "Ask an outside company?" else if (band == null) "Checking" else if (band == Band.KNOWN) "Known AI fake" else band.label
        body.text = when {
            agreeing -> "This sends up to 3 pictures of this video to Sightengine, an outside company."
            band == null -> "Looking for evidence"
            band == Band.UNVERIFIED -> "Not enough evidence. That does not mean it is real."
            else -> "This is evidence, not proof."
        }
        for ((line, s) in factLines.zip(listOf(e.declared, e.known, e.scanned, e.deep))) {
            line.text = s
            (line.parent as View).visibility = if (s.isEmpty()) View.GONE else View.VISIBLE
        }
        facts.visibility = if (agreeing) View.GONE else View.VISIBLE
        deepButton.visibility = if (agreeing || e.canDeep) View.VISIBLE else View.GONE
        deepButton.text = if (agreeing) "Agree" else "Deep check"
        button.text = if (agreeing) "Cancel" else "Close"
    }

    /** One short line in the pill for a TikTok video. Returns false when it stayed quiet. A tap opens the evidence card. */
    fun flash(v: Verdict): Boolean {
        if (!shown || details || callCard || cardOpen || alert != null || tooMany()) return false
        flashing = true
        pill.visibility = View.VISIBLE
        paint(Brand.AI, Glyphs.VOICE)
        line(when (v.band) {
            Band.DECLARED -> "Labelled as AI"
            Band.KNOWN -> "Known AI fake"
            else -> "AI video · ${percent(v)}"
        })
        ring.rows = Glyphs.ALERT
        ring.tint(Brand.AI)
        pill.removeCallbacks(collapse)
        pill.postDelayed(collapse, 4000)
        return true
    }

    /** Someone who scrolls through AI posts does not need telling each time: after three in five minutes only the tags go on. */
    private fun tooMany(): Boolean {
        val now = android.os.SystemClock.uptimeMillis()
        popped.removeAll { now - it > 300_000 }
        if (popped.size >= 3) return true
        popped.add(now)
        return false
    }

    private var voice = false
    private val popped = ArrayList<Long>()

    // --- call check: visible on top of every app for as long as it listens ---
    private var callNote: String? = null
    private var callCard = false
    private var idleNote: String? = null

    /** A short line instead of "Active" in the resting pill, or null for the usual text. */
    fun note(s: String?) {
        if (s == idleNote) return
        idleNote = s
        if (alert == null && callNote == null) idle()
    }

    /**
     * [note] is the short line in the pill, or null when no call is being checked. [card] opens the card once, when
     * listening starts. Not earlier: while the phone rings it would cover the answer and decline buttons.
     */
    fun call(note: String?, card: Boolean) {
        callNote = note
        if (note == null && callCard || alert == null && !callCard) idle()
        if (card && shown) showCall()
    }

    private fun showCall() {
        if (details || alert != null) return
        callCard = true
        pill.visibility = View.VISIBLE
        paint(Brand.ACCENT, Glyphs.PHONE)
        title.text = if (CallService.nearby) "Checking the voice nearby" else "Checking this call"
        body.text = (if (CallService.nearby) "Hold the phone close to the voice." else "Turn the speaker on and let the caller talk.") + " If it sounds like AI, the phone buzzes \"AI\" in Morse code.\nNothing is recorded or saved."
        thumb.visibility = View.GONE
        alertGlyph.visibility = View.VISIBLE
        button.text = "Stop listening"
        open()
        pill.postDelayed(collapse, 7000)
    }

    private fun paint(color: Int, glyph: List<String>) {
        title.setTextColor(color)
        line(Brand.NAME)
        pulse.start(color)
        alertGlyph.rows = glyph
        alertGlyph.background = GradientDrawable().apply { cornerRadius = dp(14).toFloat(); setColor(color) }
        pillBg.setStroke(dp(1.5f), color)
    }

    private fun open() {
        alertRow.visibility = View.VISIBLE
        button.visibility = View.VISIBLE
        ring.visibility = View.INVISIBLE
        pill.setPadding(dp(16), dp(10), dp(16), dp(16))
        pillBg.setColor(PILL)
        pillBg.cornerRadius = dp(32).toFloat()
        resizePill(minOf(ctx.resources.displayMetrics.widthPixels - dp(20), dp(420)))
        pill.removeCallbacks(collapse)
    }

    /** One short line in the pill, so nothing is covered. Returns false when it stayed quiet. A tap opens the card. [picture] is null for a voice alert. */
    fun alert(v: Verdict, picture: Bitmap?, video: Boolean): Boolean {
        if (!shown || details || callCard || cardOpen || tooMany()) return false
        pill.visibility = View.VISIBLE
        alert = v
        voice = picture == null
        paint(Brand.AI, Glyphs.VOICE)
        title.text = if (voice) "AI voice detected" else if (v.band == Band.MIXED) "Mixed: real and AI" else if (v.band == Band.KNOWN) "Known AI image" else if (video) "AI video detected" else "AI image detected"
        body.text = finding(v)
        thumb.setImageBitmap(picture)
        thumb.visibility = if (voice) View.GONE else View.VISIBLE
        alertGlyph.visibility = if (voice) View.VISIBLE else View.GONE
        line(if (v.band == Band.MIXED && !voice) "Part real, part AI" else if (v.band == Band.KNOWN && !voice) "Known AI image" else (if (voice) "AI voice" else if (video) "AI video" else "AI image") + " · ${percent(v)}")
        ring.rows = Glyphs.ALERT
        ring.tint(Brand.AI)
        pill.removeCallbacks(collapse)
        pill.postDelayed(collapse, 6000)
        return true
    }

    private fun inspect() {
        val v = alert ?: return
        details = true
        line(Brand.NAME)
        open()
        pill.removeCallbacks(collapse)
        val frames = if (v.frames > 1) "\nVideo frames checked: ${v.frames}" else ""
        val how = if (voice) "Voice scan: ${place(v)}, ${v.ms} ms\nOnly speech is checked, not music or noise"
        else "Content Credentials: not readable from the screen, only from the original file\nPixel scan: ${place(v)}, ${v.ms} ms$frames"
        body.text = "${finding(v)}\n\n$how\n\n" +
            "This is evidence, not proof. Look for the original post before you share it."
        button.text = "Close"
    }

    private fun place(v: Verdict) = if (v.engine == "Phone model") "on this phone" else "on your laptop"

    private fun finding(v: Verdict) = when {
        voice -> "${percent(v)} AI probability"
        v.band == Band.MIXED -> "Looks part real, part AI"
        v.known != null -> "Exposed before: ${v.known}"
        else -> "${percent(v)} AI probability"
    }

    private fun percent(v: Verdict) = TagView.percent(v)

    private fun resizePill(w: Int) {
        val p = pill.layoutParams as? WindowManager.LayoutParams ?: return
        p.width = w
        wm.updateViewLayout(pill, p)
    }

    /** Shows exactly these badges and removes all others. */
    fun setBadges(all: List<Badge>) {
        if (!shown) return
        val now = if (prefs.tagAll) all else all.filter { it.always || it.verdict?.band?.hasAI == true || it.voice != null }
        val ids = now.map { it.id }.toSet()
        badges.keys.filter { it !in ids }.forEach { badgeLayer.removeView(badges.remove(it)) }
        for (b in now) {
            val v = badges.getOrPut(b.id) {
                TagView(ctx).also { badgeLayer.addView(it, FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT)) }
            }
            v.set(b.verdict, b.video, b.voice)
            place(v, b.rect)
        }
    }

    fun moveBadge(id: Int, rect: Rect?) {
        val v = badges[id] ?: return
        v.visibility = if (rect == null) View.INVISIBLE else View.VISIBLE
        rect?.let { place(v, it) }
    }

    private fun place(v: View, r: Rect) {
        v.visibility = View.VISIBLE
        v.translationX = (r.left + dp(8)).toFloat()
        v.translationY = maxOf(r.top + dp(8), tagTop).toFloat() // never under the pill
    }

    companion object { private const val PILL = Brand.BACKGROUND }
}

/** The small heartbeat line in the pill. */
class PulseView(ctx: Context) : View(ctx) {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private var level = 1f
    private val anim = ValueAnimator.ofFloat(0.35f, 1f).apply {
        duration = 900
        repeatMode = ValueAnimator.REVERSE
        repeatCount = ValueAnimator.INFINITE
        addUpdateListener { level = it.animatedValue as Float; invalidate() }
    }

    fun start(color: Int) {
        paint.color = color
        if (!anim.isStarted) anim.start()
    }

    fun stop() = anim.cancel()

    override fun onDraw(c: Canvas) {
        val w = width.toFloat()
        val h = height.toFloat()
        val m = h / 2
        paint.strokeWidth = h / 9
        val a = m * 0.85f * level
        c.drawPath(Path().apply {
            moveTo(w * .05f, m); lineTo(w * .25f, m); lineTo(w * .38f, m - a); lineTo(w * .55f, m + a)
            lineTo(w * .68f, m - a * .4f); lineTo(w * .76f, m); lineTo(w * .95f, m)
        }, paint)
    }
}
