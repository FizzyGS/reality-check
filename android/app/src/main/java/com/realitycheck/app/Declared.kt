package com.realitycheck.app

import android.graphics.Rect
import android.view.accessibility.AccessibilityNodeInfo

/**
 * What TikTok's own screen says about the video in front. [video] is null when no feed video is showing. [label] is
 * TikTok's AI label, [tags] are the creator's AI hashtags. [words] and [counts] tell one video from the next.
 * [comments] is true while the comments are open: what people write there says nothing about the video.
 */
class Page(val video: Rect?, val label: String?, val tags: Set<String>, val words: Set<String>, val counts: Set<String>, val comments: Boolean)

/** Reads the strongest evidence there is: what TikTok or the creator declares. Only from text on screen, nothing is stored. */
object Declared {
    private var sawButtons = false

    fun read(root: AccessibilityNodeInfo, screen: Rect): Page {
        val w = screen.width()
        val h = screen.height()
        var video: Rect? = null
        var pager: Rect? = null
        var label: String? = null
        var buttons = false
        var comments = false
        val tags = LinkedHashSet<String>()
        val words = LinkedHashSet<String>()
        val counts = LinkedHashSet<String>()
        val queue = ArrayDeque<AccessibilityNodeInfo>().apply { add(root) }
        var seen = 0
        while (queue.isNotEmpty() && seen++ < 1200) {
            val n = queue.removeFirst()
            if (!n.isVisibleToUser) continue
            val cls = n.className?.toString().orEmpty()
            val r = Rect().also(n::getBoundsInScreen)
            val inside = r.intersect(screen)
            if (inside && (cls.endsWith("RecyclerView") || cls.endsWith("ListView")) && r.width() > w * .8f &&
                r.height() > h * .25f && r.height() < h * .85f && r.top > screen.top + h * .12f) {
                comments = true
                continue
            }
            for (i in 0 until n.childCount) n.getChild(i)?.let(queue::add)
            if (!inside || cls.endsWith("EditText")) continue
            if ((cls.endsWith("RecyclerView") || cls.endsWith("ViewPager") || cls.endsWith("ViewPager2")) && r.width() > w * .95f && r.height() > h * .8f) pager = r
            if (RegionFinder.isMedia(cls) && r.width() > w * .85f && r.height() > h * .2f &&
                (video == null || r.width() * r.height() > video.width() * video.height())) video = r
            for (raw in listOf(n.text, n.contentDescription)) {
                val t = raw?.toString()?.trim().orEmpty()
                if (t.isEmpty()) continue
                if (label == null && isLabel(t)) { label = t; continue }
                if (r.top < screen.top + h * .3f || r.top > screen.top + h * .9f) continue // the bars of the app itself, the same on every video
                if (r.left > screen.left + w * .75f) {
                    counts += t
                    if (BUTTONS.containsMatchIn(t)) buttons = true
                } else if (r.left < screen.left + w * .3f && r.top > screen.top + h * .45f) {
                    tags += aiTags(t)
                    if (t.length >= 4) words += t
                }
            }
        }
        // The camera and other TikTok screens also fill the display. Only a feed video has the like and share buttons.
        if (buttons) sawButtons = true
        // When the app hides its buttons from us altogether, a full-screen list is taken for the feed: the pictures can still be checked.
        val shown = if (buttons) video ?: Rect(screen) else if (sawButtons) null else video ?: pager
        return Page(shown, label, tags, words, counts, comments)
    }

    /** The part of the video without TikTok's own buttons and captions. They are drawn by an app, not filmed, and mislead the scan. */
    fun scanArea(video: Rect, screen: Rect, density: Float) = Rect(
        maxOf(video.left, screen.left),
        maxOf(video.top, screen.top + maxOf((screen.height() * .12f).toInt(), (84 * density).toInt())), // our own tag sits above this
        minOf(video.right, screen.left + (screen.width() * .84f).toInt()),
        minOf(video.bottom, screen.top + (screen.height() * .78f).toInt()),
    )

    /** The whole text must be the label. A caption such as "is this AI-generated?" is not one. */
    fun isLabel(text: String): Boolean {
        if (text.length > 60 || '#' in text || '?' in text || '؟' in text) return false
        if (LABEL.matches(text)) return true
        val plain = text.replace(MARKS, "")
        return ARABIC_AI.containsMatchIn(plain) && ARABIC_MADE.containsMatchIn(plain)
    }

    /** Whole hashtags only, so #ainews and words that contain "ai" do not count. */
    fun aiTags(text: String) = HASHTAG.findAll(text).map { it.groupValues[1].lowercase() }.filter { it in AI_TAGS }.map { "#$it" }.toSet()

    private val LABEL = Regex("(?i)^((creator|video|content|media|post|this|is|was|has been|contains|labell?ed|disclosed|marked|by|the|as|an?) )*" +
        "(ai[\\p{Pd}\\s]generated( (content|media|video|image|audio))?|(made|created|generated) (with|by|using) (ai|artificial intelligence))( label)?[.]?$")
    private val MARKS = Regex("\\p{Mn}") // Arabic vowel signs
    private val ARABIC_AI = Regex("(ال)?ذكاء (ال)?[اإ]صطناعي")
    private val ARABIC_MADE = Regex("نشاء|نشئ|نشأ|منش|مولد|توليد|صنع")
    private val BUTTONS = Regex("(?i)\\b(like|comment|share)|إعجاب|تعليق|مشاركة")
    private val HASHTAG = Regex("[#＃]([\\p{L}\\p{N}_]+)")
    // Not "sora" alone: on TikTok that is mostly the hero of the game Kingdom Hearts.
    private val AI_TAGS = setOf(
        "aigenerated", "aigeneratedvideo", "aigeneratedvideos", "aigeneratedcontent", "aigeneratedimages", "aigeneratedart", "aigc",
        "aivideo", "aivideos", "aiart", "aianimation", "aifilm", "aimovie", "aishorts", "aishortfilm", "aiclips", "aicreated",
        "madewithai", "createdwithai", "generatedbyai", "madebyai", "aimade", "aislop",
        "sora2", "soraai", "sora2ai", "openaisora", "veo3", "veo31", "veo3ai", "googleveo", "googleveo3",
        "kling", "klingai", "runwayml", "midjourney", "hailuoai", "seedance", "higgsfield", "pikalabs", "lumaai",
    )
}
