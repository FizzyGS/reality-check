package com.realitycheck.app

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Rect
import android.media.AudioAttributes
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.os.VibrationEffect
import android.os.Vibrator
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.abs

/**
 * The always-on radar. Loop: take a picture of the watched app, cut out its photos and videos, score the new ones,
 * draw the badges, and raise the alert when something looks AI-generated.
 */
class RadarService : AccessibilityService() {
    /** A picture we already know, recognised again by its fingerprint. */
    private class Known(var print: Long) {
        var verdict: Verdict? = null
        var voice: Verdict? = null
        val frames = ArrayDeque<Float>()
        var video = false
        var moves = 0
        var alerted = false
        var checkedAt = 0L
        var failures = 0
        var looks = 0
        val id = nextId++
    }

    /** [dx] and [dy]: where the picture starts inside its view, for players that add black bars. */
    private class Shown(val known: Known, val region: Region, var rect: Rect, val dx: Int, val dy: Int)

    private lateinit var prefs: Prefs
    private lateinit var engine: Engine
    private lateinit var finder: RegionFinder
    private lateinit var overlay: Overlay
    private val main = Handler(Looper.getMainLooper())
    private val thread = HandlerThread("radar").apply { start() }
    private val work = Handler(thread.looper)
    private val shotPool = Executors.newSingleThreadExecutor()

    // Only touched on the radar thread:
    private val memory = ArrayList<Known>()
    private var onScreen = listOf<Shown>()
    private var lastLayout = listOf<Rect>()
    private var lastShot = 0L
    private var shotGap = 340L
    private val clips = ArrayList<Clip>()
    @Volatile private var clip: Clip? = null

    @Volatile private var lastScroll = 0L
    @Volatile private var lastChange = 0L

    override fun onServiceConnected() {
        prefs = Prefs(this)
        engine = Engine(this, prefs)
        finder = RegionFinder(resources.displayMetrics.density)
        overlay = Overlay(this, prefs, onPause = { prefs.active = false }, onStopCall = {
            startService(Intent(this, CallService::class.java).setAction(CallService.STOP))
        }, onDeep = ::deepCheck)
        instance = this
        onChange?.invoke()
        // The home screen may already be open, so tell it as soon as the laptop is found or not.
        reconnect { onChange?.invoke() }
        work.post(tick)
    }

    override fun onAccessibilityEvent(e: AccessibilityEvent) {
        val now = SystemClock.uptimeMillis()
        lastChange = now
        if (e.eventType == AccessibilityEvent.TYPE_VIEW_SCROLLED && e.packageName in Prefs.TIKTOK) {
            // Only the feed itself counts, not a line of text or a row of pictures that moves inside a video.
            val tall = e.source?.let { Rect().also(it::getBoundsInScreen).height() > resources.displayMetrics.heightPixels * .6f } ?: true
            if (!tall) return
            lastScroll = now
            clip?.let { it.swiped = true; overlay.moveBadge(it.id, null) } // the next video may not wear this tag for a moment
        } else if (e.eventType == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
            lastScroll = now
            work.removeCallbacks(follow)
            work.postAtFrontOfQueue(follow)
        }
    }

    override fun onInterrupt() = Unit

    override fun onDestroy() {
        instance = null
        onChange?.invoke()
        work.removeCallbacksAndMessages(null)
        thread.quitSafely()
        shotPool.shutdown()
        if (::overlay.isInitialized) overlay.hide()
        super.onDestroy()
    }

    /** True while an app from the watch list is in front. The voice scan listens only then. */
    @Volatile var watching = false
        private set

    fun scanVoice(pcm: ByteArray): Verdict? = engine.scanVoice(pcm)

    fun voiceAlert(v: Verdict) {
        // During a call the phone may be at the ear or face down, so the buzz never depends on what the pill shows.
        main.post { if (overlay.alert(v, null, false) && !CallService.on) buzz() }
        if (CallService.on) vibrate(VibrationEffect.createWaveform(MORSE_AI, -1))
        // With one picture on screen the sound can only belong to it, so its tag says so too.
        if (!CallService.on) work.post { onScreen.singleOrNull()?.let { it.known.voice = v; publish() } }
    }

    /** The short line in the pill during a call check. Null ends it. */
    fun callNote(s: String?, card: Boolean = false) {
        main.post { if (s != null) overlay.show(); overlay.call(s, card) }
        onChange?.invoke()
    }

    private fun buzz() = vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_DOUBLE_CLICK))

    @Suppress("DEPRECATION") // The newer calls need Android 12 and 13, this one also works on 11.
    private fun vibrate(e: VibrationEffect) = getSystemService(Vibrator::class.java)
        .vibrate(e, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY).build())

    fun engineStatus() = if (::engine.isInitialized) engine.status else "Starting"

    val trouble get() = if (::engine.isInitialized) engine.trouble else null

    /** Voices, calls and text are checked on the laptop only. */
    val laptopReady get() = ::engine.isInitialized && engine.onLaptop

    fun reconnect(done: () -> Unit) {
        work.post { engine.findLaptop(force = true); main.post(done) }
    }

    /** Keeps badges glued to their pictures while the feed moves. */
    private val follow = object : Runnable {
        override fun run() {
            for (s in onScreen) {
                val n = s.region.node
                if (n == null) {
                    main.post { overlay.moveBadge(s.known.id, null) }
                    continue
                }
                val r = Rect()
                // A big jump means the app reused this view for another post: hide until the next scan.
                val ok = n.refresh() && n.isVisibleToUser && r.also(n::getBoundsInScreen).height() > 0 && run { r.offset(s.dx, s.dy); true } &&
                    abs(r.top - s.rect.top) < resources.displayMetrics.heightPixels / 3
                if (ok) s.rect = r
                main.post { overlay.moveBadge(s.known.id, if (ok) r else null) }
            }
            if (SystemClock.uptimeMillis() - lastScroll < 250) work.postDelayed(this, 24)
        }
    }

    private val tick = object : Runnable {
        override fun run() {
            var wait = 700L
            try {
                wait = step()
            } catch (t: Throwable) {
                Log.e(Engine.TAG, "scan step failed", t)
            }
            work.postDelayed(this, wait)
        }
    }

    /** One round. Returns how long to wait before the next. */
    private fun step(): Long {
        val window = windows.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_APPLICATION && it.isActive }
        val root = window?.root
        val pkg = root?.packageName?.toString()
        if (clip != null && pkg !in Prefs.TIKTOK) leaveClip()
        if (root == null || pkg == null || !prefs.active || !prefs.watches(pkg)) {
            onScreen = emptyList()
            watching = false
            // During a call check the pill stays up over every app, so nobody is listened to without seeing it.
            main.post { if (CallService.on) overlay.setBadges(emptyList()) else overlay.hide() }
            return 500
        }
        watching = true
        main.post { overlay.show(); overlay.feed(pkg in Prefs.TIKTOK) }

        val bounds = Rect().also(window::getBoundsInScreen)
        if (pkg in Prefs.TIKTOK) return stepTikTok(root, window.id, bounds)
        val before = finder.fromLayout(root, bounds)
        val shot = capture(window.id, bounds) ?: return 400
        if (hiddenByVoices(shot)) return 600
        var regions = finder.fromLayout(root, bounds)
        val now0 = SystemClock.uptimeMillis()
        if (regions.isEmpty()) {
            if (now0 - lastScroll < 400) return 150
            regions = finder.fromPixels(shot, bounds)
        } else {
            // The picture and the layout are read at slightly different moments. While the feed moves they disagree and
            // the cut-out would be shifted, so only trust regions that stood still. Browsers report positions late, so
            // there a region must also match the previous round.
            regions = regions.filter { r -> before.any { samePlace(it.rect, r.rect) } }
            if (pkg in BROWSERS && now0 - lastScroll < 1500) {
                regions = regions.filter { r -> lastLayout.any { samePlace(it, r.rect) } }
            }
        }
        lastLayout = before.map { Rect(it.rect) }
        val settled = now0 - lastScroll > 900

        val old = onScreen
        val now = ArrayList<Shown>()
        val toScan = ArrayList<Pair<Shown, Bitmap>>()
        for (region in regions) {
            val area = Rect(region.rect)
            // Before Android 14 our own badge is in the screenshot, so leave out the strip it sits in.
            if (Build.VERSION.SDK_INT < 34) area.top += (38 * resources.displayMetrics.density).toInt()
            var crop = cut(shot, area, bounds) ?: continue
            var dx = 0
            var dy = 0
            withoutBars(crop)?.let { b ->
                // Even bars above and below come from a player, so the tag goes on the picture itself. Uneven ones are
                // usually just a dark picture, and there the tag stays in the corner.
                if (abs(b.top - (crop.height - b.bottom)) < crop.height / 12) { dx = b.left; dy = b.top }
                crop = Bitmap.createBitmap(crop, b.left, b.top, b.width(), b.height())
            }
            if (!RegionFinder.isPhotoLike(crop)) continue
            val print = RegionFinder.fingerprint(crop)
            val known = recognise(print, region, old, settled)
            if (now.any { it.known === known }) continue
            val s = Shown(known, region, Rect(region.rect).apply { offset(dx, dy) }, dx, dy)
            now.add(s)
            if (needsScan(known)) toScan.add(s to crop)
        }
        onScreen = now
        publish()

        if (toScan.isNotEmpty()) {
            // Biggest first, a few per round, so the post you are looking at gets its answer soonest.
            val batch = toScan.sortedByDescending { it.second.width * it.second.height }.take(3)
            val res = engine.scan(batch.map { it.second })
            batch.forEachIndexed { i, (s, crop) -> learn(s.known, res.getOrNull(i), crop) }
            publish()
        }
        val busy = toScan.size > 3 || onScreen.any { it.known.video } || SystemClock.uptimeMillis() - lastChange < 1500
        return if (busy) 120 else 600
    }

    /**
     * Voices uses Android's screen sharing, and while that runs Android 15 can hide an app's picture: every screenshot is
     * black. Some apps, Chrome for one, also refuse to share their sound. The pill says so, and when an app does both,
     * Voices switches off, because it would blind the picture check for nothing.
     */
    private fun hiddenByVoices(shot: Bitmap): Boolean {
        val black = VoiceService.on && Bitmap.createScaledBitmap(shot, 24, 24, true).let { s ->
            IntArray(576).also { s.getPixels(it, 0, 24, 0, 0, 24, 24) }.all { it and 0xFFFFFF == 0 }
        }
        blackShots = if (black) blackShots + 1 else 0
        val hidden = blackShots >= 3
        if (hidden && VoiceService.blocked) {
            stopService(Intent(this, VoiceService::class.java))
            blackShots = 0
            tell("Voices off: blocked in this app", 7000)
        } else {
            tell(if (hidden) "Voices only: pictures are hidden" else if (VoiceService.blocked) "This app blocks voice checks" else engine.trouble)
        }
        return black
    }

    private var blackShots = 0
    private var toldUntil = 0L

    /** Puts a short line in the resting pill. [ms] keeps it there for a while. */
    private fun tell(s: String?, ms: Long = 0) {
        val now = SystemClock.uptimeMillis()
        if (now < toldUntil) return
        toldUntil = now + ms
        main.post { overlay.note(s) }
    }

    private fun recognise(print: Long, region: Region, old: List<Shown>, settled: Boolean): Known {
        // Same place, no scrolling, different pixels: the picture is moving, so it is a video.
        if (settled) {
            old.firstOrNull { samePlace(it.region.rect, region.rect) }?.let { s ->
                val moved = RegionFinder.distance(s.known.print, print)
                // Three changes in a row, so a page that is still settling is not mistaken for a video.
                s.known.moves = if (moved in 3..28) s.known.moves + 1 else 0
                if (s.known.moves >= 3) s.known.video = true
                if (moved <= 28) {
                    s.known.print = print
                    // Perhaps another picture took this place while a page was loading: the old answer is not about this one.
                    if (moved > 5 && !s.known.video) {
                        s.known.verdict = null
                        s.known.frames.clear()
                        s.known.failures = 0
                        s.known.looks = 0
                        s.known.alerted = false
                    }
                    return s.known
                }
            }
        }
        memory.lastOrNull { RegionFinder.distance(it.print, print) <= 5 }?.let { return it }
        return Known(print).also {
            memory.add(it)
            if (memory.size > 300) memory.removeAt(0)
        }
    }

    private fun samePlace(a: Rect, b: Rect) =
        abs(a.left - b.left) + abs(a.top - b.top) + abs(a.right - b.right) + abs(a.bottom - b.bottom) < 24

    private fun needsScan(k: Known): Boolean {
        if (k.verdict == null) return k.failures < 3
        // Pages show a blurred preview first, and that looks harmless. So a picture without a warning gets a second look.
        if (!k.video && k.looks < 2 && k.failures < 3 && !k.verdict!!.band.hasAI) return SystemClock.uptimeMillis() - k.checkedAt > 1500
        return k.video && k.frames.size < MAX_FRAMES && SystemClock.uptimeMillis() - k.checkedAt > 350
    }

    private fun learn(k: Known, v: Verdict?, crop: Bitmap) {
        k.checkedAt = SystemClock.uptimeMillis()
        if (v == null) {
            k.failures++
            return
        }
        if (k.looks++ == 0) prefs.count(checked = 1)
        if (!k.video) k.frames.clear()
        k.frames.addLast(v.p)
        val p = joinFrames(k.frames)
        k.verdict = v.copy(p = p, band = engineBand(v, p, k.video), frames = k.frames.size)
        Log.i(Engine.TAG, "scan id=${k.id} p=${"%.3f".format(p)} band=${k.verdict!!.band} video=${k.video} frames=${k.frames.size} engine=${v.engine} ms=${v.ms}")
        if (k.verdict!!.band.hasAI && !k.alerted && (!k.video || k.frames.size >= 2)) {
            k.alerted = true
            prefs.count(flagged = 1)
            val pic = Bitmap.createScaledBitmap(crop, 200, 200 * crop.height / crop.width, true)
            val verdict = k.verdict!!
            main.post { if (overlay.alert(verdict, pic, k.video)) buzz() }
        }
    }

    private fun engineBand(v: Verdict, p: Float, video: Boolean) =
        if (!video || v.band == Band.KNOWN) v.band else engine.edgesFor(v).band(p, video)

    // --- TikTok: the whole screen is one video, so everything found out about it is kept together ---

    private class Clip(var page: Page) {
        val id = nextId++
        val since = SystemClock.uptimeMillis()
        @Volatile var swiped = false
        var label: String? = null
        val tags = LinkedHashSet<String>()
        val frames = ArrayDeque<Float>()
        var known: String? = null
        var last: Verdict? = null
        val pictures = ArrayDeque<Bitmap>() // for Deep check, only in memory and only while this video is in front
        var deep: Engine.Deep? = null
        var asking = false
        var alerted = false
    }

    private var steadyAt = 0L
    private var lastPing = 0L

    private fun stepTikTok(root: AccessibilityNodeInfo, windowId: Int, bounds: Rect): Long {
        onScreen = emptyList()
        val now = SystemClock.uptimeMillis()
        // Wait until the swipe is over, but not forever: some versions report scrolling all the time.
        if (now - lastScroll < 250 && now - steadyAt < 2500) return 80
        steadyAt = now
        if (now - lastPing > 4000) { lastPing = now; engine.findLaptop(force = true) }
        if (!VoiceService.on) tell(engine.trouble)

        val page = Declared.read(root, bounds)
        if (page.comments) return 400
        val video = page.video ?: run { if (clip != null) leaveClip(); return 400 }
        val c = clipFor(page)
        page.label?.let { c.label = it }
        c.tags += page.tags
        show(c)

        val enough = c.frames.size >= MAX_FRAMES && c.pictures.isNotEmpty()
        if (enough || overlay.cardOpen) return 350
        val shot = capture(windowId, bounds) ?: return 200
        if (VoiceService.on && hiddenByVoices(shot)) return 600
        var crop = cut(shot, Declared.scanArea(video, bounds, resources.displayMetrics.density), bounds) ?: return 400
        if (crop !== shot) shot.recycle()
        withoutBars(crop)?.let { b ->
            val whole = crop
            crop = Bitmap.createBitmap(whole, b.left, b.top, b.width(), b.height())
            if (crop !== whole) whole.recycle()
        }
        if (!RegionFinder.isPhotoLike(crop)) { show(c); return 200 }
        val small = if (crop.width <= SCAN_WIDTH) crop else Bitmap.createScaledBitmap(crop, SCAN_WIDTH, crop.height * SCAN_WIDTH / crop.width, true)
        val v = engine.scan(listOf(small), video = true).firstOrNull()
        if (small !== crop) small.recycle()
        // Swiped or opened the card while the picture was taken or checked: it may not show this video.
        if (lastScroll > now || overlay.cardOpen) return 60
        if (v != null) {
            if (c.frames.isEmpty()) prefs.count(checked = 1)
            // The laptop and the phone model score differently, so their frames are never joined. The laptop's count for more.
            if (c.last != null && c.last!!.engine != v.engine) {
                if (v.engine == "Phone model") { show(c); return 200 }
                c.frames.clear()
            }
            c.last = v
            c.frames.addLast(v.p)
            if (v.known != null) c.known = v.known
            c.pictures.addLast(crop)
            if (c.pictures.size > 3) c.pictures.removeFirst()
            Log.i(Engine.TAG, "clip ${c.id} p=${"%.3f".format(v.p)} joined=${"%.3f".format(joinFrames(c.frames))} frames=${c.frames.size} engine=${v.engine} ms=${v.ms}")
        }
        show(c)
        return 60
    }

    /** The video this page shows: the current one, one seen a moment ago, or a new one. */
    private fun clipFor(page: Page): Clip {
        val cur = clip
        val c = cur?.takeIf { same(it, page, it.swiped) } ?: clips.lastOrNull { same(it, page, true) } ?: Clip(page).also {
            clips.add(it)
            if (clips.size > 40) clips.removeAt(0)
        }
        if (c !== cur) cur?.pictures?.clear()
        c.swiped = false
        if (page.words.isNotEmpty()) c.page = page
        clip = c
        return c
    }

    /** After a swipe the like and comment counts must match too: a creator often uses the same words on every video. */
    private fun same(c: Clip, page: Page, swiped: Boolean): Boolean {
        val old = c.page
        if (old.words.isEmpty() || page.words.isEmpty()) return c === clip && !swiped
        if (old.words.maxBy { it.length } != page.words.maxBy { it.length } && shared(old.words, page.words) < .5f) return false
        return !swiped || old.counts == page.counts || shared(old.counts, page.counts) >= .5f
    }

    private fun shared(a: Set<String>, b: Set<String>) = if (a.isEmpty() || b.isEmpty()) 0f else (a intersect b).size / (a union b).size.toFloat()

    private fun leaveClip() {
        clip?.pictures?.clear()
        clip = null
        main.post { overlay.setBadges(emptyList()); overlay.evidence(null) }
    }

    /** The strongest evidence decides what the tag says. Null while checking. A video is never called real. */
    private fun judge(c: Clip): Verdict? {
        val last = c.last
        val p = if (c.frames.isEmpty()) 0f else joinFrames(c.frames)
        val scan = if (last == null || c.frames.size < MIN_FRAMES) null else engine.edgesFor(last).band(p, true)
        val deep = c.deep
        val band = when {
            c.label != null -> Band.DECLARED
            c.known != null -> Band.KNOWN
            scan?.hasAI == true -> scan
            deep?.ai == true -> Band.LIKELY_AI
            c.tags.isNotEmpty() -> Band.TAGS
            scan != null || SystemClock.uptimeMillis() - c.since > 9000 -> Band.UNVERIFIED // also when no picture could be judged
            else -> return null
        }
        return Verdict(if (scan?.hasAI != true && deep != null) deep.p else p, band, last?.engine ?: "", last?.ms ?: 0, c.frames.size, c.known)
    }

    private fun show(c: Clip) {
        val v = judge(c)
        val last = c.last
        val place = if (last?.engine == "Phone model") "on this phone" else "on your laptop"
        val p = if (c.frames.isEmpty()) 0f else joinFrames(c.frames)
        val found = if (last == null || c.frames.size < MIN_FRAMES) null else engine.edgesFor(last).band(p, true)
        val e = Evidence(
            c.id, v,
            declared = c.label?.let { "TikTok says: $it" } ?: if (c.tags.isNotEmpty()) "Creator's tags: ${c.tags.take(3).joinToString(" ")}" else "No AI label or AI tags on it",
            known = c.known?.let { "Copy of a fake exposed before: $it" } ?: if (last == null) "Checking" else if (last.engine == "Phone model") "Needs the laptop" else "Not on our list of exposed fakes",
            scanned = when {
                found == null -> if (c.frames.isEmpty() && v?.band == Band.UNVERIFIED) "Nothing here we could judge" else "Checking"
                found == Band.LIKELY_AI -> "Looks AI-made, ${percent(p)}, ${c.frames.size} frames $place"
                else -> "No clear signs in ${c.frames.size} frames $place"
            },
            deep = c.deep?.let { d ->
                d.problem ?: if (d.ai) "Sightengine: AI, ${percent(d.p)}${d.maker?.let { m -> ", like $m" } ?: ""}" else "Sightengine found no clear signs"
            } ?: if (c.asking) "Asking Sightengine" else if (engine.deepReady) "Not done" else "",
            canDeep = engine.deepReady && c.pictures.isNotEmpty() && !c.asking && c.deep?.problem.let { c.deep == null || it != null },
        )
        val at = c.page.video ?: return
        val flash = v != null && v.band.hasAI && !c.alerted
        if (flash) { c.alerted = true; prefs.count(flagged = 1) }
        val tag = Badge(c.id, Rect(at.left, 0, at.right, at.bottom), v, video = true, always = true)
        main.post {
            if (c !== clip || c.swiped) return@post
            overlay.setBadges(listOf(tag))
            overlay.evidence(e)
            if (flash && overlay.flash(v!!)) buzz()
        }
    }

    private fun percent(p: Float) = "${(p * 100).toInt().coerceIn(1, 99)}%"

    /** Runs only after a tap on Deep check. */
    private fun deepCheck(id: Int) {
        work.post {
            val c = clip?.takeIf { it.id == id && !it.asking && it.pictures.isNotEmpty() } ?: return@post
            val pics = c.pictures.toList()
            c.asking = true
            show(c)
            kotlin.concurrent.thread {
                val d = engine.deep(pics)
                work.post { c.deep = d; c.asking = false; if (clip === c) show(c) }
            }
        }
    }

    private fun publish() {
        val list = onScreen.map { Badge(it.known.id, Rect(it.rect), it.known.verdict, it.known.video, it.known.voice) }
        main.post { overlay.setBadges(list) }
    }

    /**
     * The part of a picture inside pure black bars, or null when there are none. Full-screen players add them, and
     * scanned along with the picture they made a real photo look AI-made.
     */
    private fun withoutBars(b: Bitmap): Rect? {
        fun black(c: Int) = (c shr 16 and 255) < 6 && (c shr 8 and 255) < 6 && (c and 255) < 6
        // A stray caption or watermark may not count as picture, so a line is black when 97% of it is.
        fun rowBlack(y: Int) = (0 until 64).count { black(b.getPixel(it * (b.width - 1) / 63, y)) } >= 62
        fun colBlack(x: Int) = (0 until 64).count { black(b.getPixel(x, it * (b.height - 1) / 63)) } >= 62
        var top = 0
        var bottom = b.height
        var left = 0
        var right = b.width
        while (top < bottom && rowBlack(top)) top += 2
        while (bottom > top && rowBlack(bottom - 1)) bottom -= 2
        while (left < right && colBlack(left)) left += 2
        while (right > left && colBlack(right - 1)) right -= 2
        val bars = b.width * b.height - (right - left) * (bottom - top)
        if (right - left < 200 || bottom - top < 200 || bars < b.width * b.height / 20) return null
        return Rect(left, top, right, bottom)
    }

    private fun cut(shot: Bitmap, r: Rect, bounds: Rect): Bitmap? {
        val x = (r.left - bounds.left).coerceAtLeast(0)
        val y = (r.top - bounds.top).coerceAtLeast(0)
        val w = r.width().coerceAtMost(shot.width - x)
        val h = r.height().coerceAtMost(shot.height - y)
        return if (w < 100 || h < 100) null else Bitmap.createBitmap(shot, x, y, w, h)
    }

    /** Android limits how often a screenshot may be taken: 3 per second on newer versions, 1 per second on older ones. */
    private fun capture(windowId: Int, bounds: Rect): Bitmap? {
        val wait = lastShot + shotGap - SystemClock.uptimeMillis()
        if (wait > 0) SystemClock.sleep(wait)
        lastShot = SystemClock.uptimeMillis()
        // Pictures live outside the memory Android watches closely. Left alone they grew to 2 GB in a few minutes of scrolling.
        if (android.os.Debug.getNativeHeapAllocatedSize() > 200_000_000L) Runtime.getRuntime().gc()

        var out: Bitmap? = null
        val latch = CountDownLatch(1)
        val cb = object : TakeScreenshotCallback {
            override fun onSuccess(s: ScreenshotResult) {
                s.hardwareBuffer.use { hb ->
                    val hw = Bitmap.wrapHardwareBuffer(hb, s.colorSpace)
                    out = hw?.copy(Bitmap.Config.ARGB_8888, false)
                    hw?.recycle()
                }
                latch.countDown()
            }

            override fun onFailure(code: Int) {
                Log.w(Engine.TAG, "screenshot refused, code $code")
                if (code == ERROR_TAKE_SCREENSHOT_INTERVAL_TIME_SHORT) shotGap = 1010L
                latch.countDown()
            }
        }
        // From Android 14 we can photograph the app's window alone, so our own badges are never in the picture.
        if (Build.VERSION.SDK_INT >= 34) takeScreenshotOfWindow(windowId, shotPool, cb)
        else takeScreenshot(android.view.Display.DEFAULT_DISPLAY, shotPool, cb)
        latch.await(1500, TimeUnit.MILLISECONDS)
        val full = out ?: return null
        if (Build.VERSION.SDK_INT >= 34 || bounds.width() >= full.width && bounds.height() >= full.height) return full
        return cut(full, bounds, Rect(0, 0, full.width, full.height))
    }

    companion object {
        private const val MAX_FRAMES = 8
        private const val MIN_FRAMES = 3 // no answer about a video before this many: one odd frame must not turn a real video red
        private const val SCAN_WIDTH = 480 // finds as much as larger ones (bench/tiktok_real.py) and travels faster over Wi-Fi

        /** "AI" in Morse code, twice: dot dash, dot dot. Milliseconds, silence first. */
        private val MORSE_AI = longArrayOf(0, 150, 150, 450, 450, 150, 150, 150, 1050, 150, 150, 450, 450, 150, 150, 150)

        private val BROWSERS = setOf("com.android.chrome", "com.sec.android.app.sbrowser")
        private var nextId = 1
        /** Lets the settings screen update itself when the service starts or stops. */
        var onChange: (() -> Unit)? = null
        @Volatile var instance: RadarService? = null
            private set
    }
}
