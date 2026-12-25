package com.realitycheck.app

import android.graphics.Bitmap
import android.graphics.Rect
import android.view.accessibility.AccessibilityNodeInfo
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** A picture or video on screen. [node] lets the badge follow it while the feed scrolls. */
class Region(val rect: Rect, val node: AccessibilityNodeInfo?)

/** Finds the photos and videos on screen: first from the app's own layout, then by looking at the pixels. */
class RegionFinder(private val density: Float) {
    private val minW = (130 * density).toInt()
    private val minH = (100 * density).toInt()

    fun fromLayout(root: AccessibilityNodeInfo, screen: Rect): List<Region> {
        val found = ArrayList<Region>()
        val queue = ArrayDeque<AccessibilityNodeInfo>().apply { add(root) }
        var seen = 0
        while (queue.isNotEmpty() && seen++ < 900) {
            val n = queue.removeFirst()
            if (!n.isVisibleToUser) continue
            val r = Rect().also(n::getBoundsInScreen)
            if (r.intersect(screen) && r.width() >= minW && r.height() >= minH && looksLikeMedia(n)) {
                found.add(Region(r, n))
            }
            for (i in 0 until n.childCount) n.getChild(i)?.let(queue::add)
        }
        return dropNested(found)
    }

    private fun looksLikeMedia(n: AccessibilityNodeInfo): Boolean {
        val cls = n.className?.toString().orEmpty()
        if (isMedia(cls)) return true
        // Google Images in a browser reports each picture as one large button with the title as its text.
        if (cls.endsWith("Button") && n.childCount == 0) return true
        if (!n.text.isNullOrBlank()) return false
        val id = n.viewIdResourceName?.substringAfter('/').orEmpty()
        val hint = "$id ${n.contentDescription ?: ""}"
        return n.childCount <= 3 && MEDIA_WORDS.containsMatchIn(hint)
    }

    /** Photo grids nest images in containers: keep the inner ones, and drop near-duplicates of the same area. */
    private fun dropNested(all: List<Region>): List<Region> {
        val out = ArrayList<Region>()
        for (r in all.sortedBy { it.rect.width() * it.rect.height() }) {
            if (out.none { overlap(it.rect, r.rect) > 0.6f }) out.add(r)
        }
        return out.sortedBy { it.rect.top }.take(8)
    }

    /** Share of the smaller rectangle that the two have in common. */
    private fun overlap(a: Rect, b: Rect): Float {
        val i = Rect(a)
        if (!i.intersect(b)) return 0f
        return i.width().toFloat() * i.height() / min(a.width() * a.height(), b.width() * b.height())
    }

    /**
     * Fallback for apps that hide their layout. Finds blocks that are not the page background: text lines leave
     * gaps, photos fill the area.
     */
    fun fromPixels(shot: Bitmap, screen: Rect): List<Region> {
        val cell = max(8, (8 * density).toInt())
        val w = shot.width / cell
        val h = shot.height / cell
        if (w < 8 || h < 8) return emptyList()
        val small = Bitmap.createScaledBitmap(shot, w * 2, h * 2, true)
        val px = IntArray(w * h * 4).also { small.getPixels(it, 0, w * 2, 0, 0, w * 2, h * 2) }
        val bg = px.toList().groupingBy { it and 0xF0F0F0 }.eachCount().maxBy { it.value }.key
        fun away(c: Int) = abs((c shr 16 and 0xFF) - (bg shr 16 and 0xFF)) +
            abs((c shr 8 and 0xFF) - (bg shr 8 and 0xFF)) + abs((c and 0xFF) - (bg and 0xFF)) > 60
        val mask = BooleanArray(w * h) { i ->
            val x = i % w * 2
            val y = i / w * 2
            listOf(y * w * 2 + x, y * w * 2 + x + 1, (y + 1) * w * 2 + x, (y + 1) * w * 2 + x + 1).count { away(px[it]) } >= 3
        }
        val out = ArrayList<Region>()
        var top = -1
        for (y in 0..h) {
            val filled = y < h && (0 until w).count { mask[y * w + it] } > w * 0.45
            if (filled && top < 0) top = y
            if (!filled && top >= 0) {
                if ((y - top) * cell >= minH) {
                    val cols = (0 until w).filter { x -> (top until y).count { mask[it * w + x] } > (y - top) * 0.6 }
                    if (cols.isNotEmpty() && (cols.last() - cols.first() + 1) * cell >= minW) {
                        val r = Rect(cols.first() * cell, top * cell, (cols.last() + 1) * cell, y * cell)
                        r.offset(screen.left, screen.top)
                        out.add(Region(r, null))
                    }
                }
                top = -1
            }
        }
        return out.take(6)
    }

    companion object {
        private val MEDIA_CLASSES = listOf("ImageView", ".Image", "SurfaceView", "TextureView", "VideoView")
        private val MEDIA_WORDS = Regex("(?i)\\b(image|photo|video|picture|gif|reel)|media|thumbnail|player")

        fun isMedia(cls: String) = MEDIA_CLASSES.any(cls::endsWith)

        /** 64-bit fingerprint: is each cell brighter than its right-hand neighbour? Similar pictures differ in few bits. */
        fun fingerprint(b: Bitmap): Long {
            val s = Bitmap.createScaledBitmap(Bitmap.createScaledBitmap(b, 72, 64, true), 9, 8, true)
            var bits = 0L
            for (y in 0..7) for (x in 0..7) {
                bits = bits shl 1 or (if (luma(s.getPixel(x, y)) > luma(s.getPixel(x + 1, y))) 1L else 0L)
            }
            return bits
        }

        /** Flat areas (loading placeholders, plain banners, icons on white) are not photos. */
        fun isPhotoLike(b: Bitmap): Boolean {
            val s = Bitmap.createScaledBitmap(b, 24, 24, true)
            val px = IntArray(576).also { s.getPixels(it, 0, 24, 0, 0, 24, 24) }
            return px.map { it and 0xF0F0F0 }.toSet().size >= 28
        }

        fun distance(a: Long, b: Long) = java.lang.Long.bitCount(a xor b)

        private fun luma(c: Int) = (c shr 16 and 0xFF) * 3 + (c shr 8 and 0xFF) * 6 + (c and 0xFF)
    }
}
