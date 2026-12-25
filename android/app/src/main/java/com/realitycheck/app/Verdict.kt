package com.realitycheck.app

import kotlin.math.exp
import kotlin.math.ln

enum class Band(val label: String, val color: Int, val glyph: List<String>) {
    LIKELY_REAL("Likely real", Brand.REAL, Glyphs.CHECK),
    UNVERIFIED("Unverified", Brand.UNSURE, Glyphs.ASK),
    LIKELY_AI("Likely AI", Brand.AI, Glyphs.ALERT),
    KNOWN("Known AI image", Brand.AI, Glyphs.ALERT), // a copy of a famous fake. Only the laptop has the list
    MIXED("Mixed", 0xFFFF9A3D.toInt(), Glyphs.HALF), // part real, part AI. Only the laptop can tell
    DECLARED("Labelled AI", Brand.AI, Glyphs.ALERT), // TikTok's own label is on the video
    TAGS("Creator's tags say AI", 0xFFFF9A3D.toInt(), Glyphs.TEXT); // only the creator's hashtags, so softer and never a buzz

    val hasAI get() = this == LIKELY_AI || this == MIXED || this == KNOWN || this == DECLARED
}

/** One finished check. [p] is the probability that the picture is AI-generated. */
data class Verdict(val p: Float, val band: Band, val engine: String, val ms: Long, val frames: Int = 1, val known: String? = null)

/** Band edges. The laptop sends its own; the phone model has separate ones, measured in bench/. */
data class Edges(val real: Float, val ai: Float, val videoAi: Float) {
    /** Videos need a clearer score than photos, and are never called real: apps squeeze them until the traces of AI are gone. */
    fun band(p: Float, video: Boolean) = when {
        p >= (if (video) videoAi else ai) -> Band.LIKELY_AI
        p <= real && !video -> Band.LIKELY_REAL
        else -> Band.UNVERIFIED
    }
}

/** Joins the scores of several video frames: average in logit space, so one odd frame cannot decide alone. */
fun joinFrames(ps: Collection<Float>): Float {
    val mean = ps.map { val q = it.coerceIn(0.001f, 0.999f); ln(q / (1 - q)) }.average()
    return (1 / (1 + exp(-mean))).toFloat()
}
