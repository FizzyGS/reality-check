package com.realitycheck.app

import android.content.Context

class Prefs(ctx: Context) {
    private val p = ctx.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var active: Boolean
        get() = p.getBoolean("active", true)
        set(v) = p.edit().putBoolean("active", v).apply()

    /** Laptop address on Wi-Fi, for example 192.168.137.1:8756. Empty means USB only. */
    var lanAddress: String
        get() = p.getString("lan", "")!!
        set(v) = p.edit().putString("lan", v.trim()).apply()

    var pairingCode: String
        get() = p.getString("code", "")!!
        set(v) = p.edit().putString("code", v.trim()).apply()

    var phoneOnly: Boolean
        get() = p.getBoolean("phoneOnly", false)
        set(v) = p.edit().putBoolean("phoneOnly", v).apply()

    /** Off: only AI gets a tag. On: also real, unverified and still checking. */
    var tagAll: Boolean
        get() = p.getBoolean("tagAll", false)
        set(v) = p.edit().putBoolean("tagAll", v).apply()

    /** False: the pill then shows itself only for an alert. */
    var keepPill: Boolean
        get() = p.getBoolean("keepPill", true)
        set(v) = p.edit().putBoolean("keepPill", v).apply()

    /** True once the person agreed that Deep check sends pictures to an outside company. */
    var deepAgreed: Boolean
        get() = p.getBoolean("deepAgreed", false)
        set(v) = p.edit().putBoolean("deepAgreed", v).apply()

    // Two numbers for today, shown on the home screen. No pictures, apps or times are kept.
    private fun today() = java.time.LocalDate.now().toEpochDay()
    val checked get() = if (p.getLong("day", 0) == today()) p.getInt("checked", 0) else 0
    val flagged get() = if (p.getLong("day", 0) == today()) p.getInt("flagged", 0) else 0
    fun count(checked: Int = 0, flagged: Int = 0) =
        p.edit().putInt("checked", this.checked + checked).putInt("flagged", this.flagged + flagged).putLong("day", today()).apply()

    /** Only TikTok at first. The other apps are off until someone picks them. */
    fun watches(pkg: String) = pkg in APPS && p.getBoolean("app:$pkg", pkg in TIKTOK)
    fun setWatches(pkg: String, on: Boolean) = p.edit().putBoolean("app:$pkg", on).apply()

    companion object {
        val TIKTOK = setOf("com.zhiliaoapp.musically", "com.ss.android.ugc.trill")

        /** Only these apps are ever looked at. Everything else (banking, messages, passwords) is ignored. */
        val APPS = linkedMapOf(
            "com.twitter.android" to "X",
            "com.instagram.android" to "Instagram",
            "com.zhiliaoapp.musically" to "TikTok",
            "com.ss.android.ugc.trill" to "TikTok",
            "com.facebook.katana" to "Facebook",
            "com.reddit.frontpage" to "Reddit",
            "com.google.android.youtube" to "YouTube",
            "com.android.chrome" to "Chrome",
            "com.sec.android.app.sbrowser" to "Samsung Internet",
            "com.google.android.apps.photos" to "Google Photos",
        )
    }
}
