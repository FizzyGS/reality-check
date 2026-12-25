package com.realitycheck.app

import android.Manifest
import android.app.Activity
import android.app.Dialog
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.Window
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** The home screen: one dial that shows the radar working, four tiles for what it checks, and the settings below. */
class MainActivity : Activity() {
    private lateinit var prefs: Prefs
    private lateinit var ui: Ui
    private lateinit var list: LinearLayout
    private lateinit var dial: DialView
    private lateinit var state: TextView
    private lateinit var detail: TextView
    private lateinit var power: TextView
    private lateinit var howTo: TextView
    private lateinit var voices: Tile
    private lateinit var calls: Tile
    private lateinit var engineNote: TextView
    private lateinit var laptop: TextView
    private lateinit var phone: TextView

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        prefs = Prefs(this)
        ui = Ui(this)
        list = ui.column().apply { setPadding(ui.dp(18), ui.dp(20), ui.dp(18), ui.dp(44)) }
        setContentView(ScrollView(this).apply { isVerticalScrollBarEnabled = false; addView(list) })

        val head = ui.row()
        head.addView(ImageView(this).apply { setImageResource(R.drawable.logo) }, LinearLayout.LayoutParams(ui.dp(40), ui.dp(40)))
        val names = ui.column().apply { setPadding(ui.dp(12), 0, 0, 0) }
        names.addView(ui.text(Brand.NAME, 21f, strong = true))
        names.addView(ui.text(Brand.SLOGAN, 14f, Brand.MUTED))
        head.addView(names)
        list.addView(head)

        // The dial: today's count in the middle, words under the number.
        val hero = FrameLayout(this)
        dial = DialView(this)
        hero.addView(dial, FrameLayout.LayoutParams(ui.dp(272), ui.dp(272), Gravity.CENTER))
        val words = ui.column().apply { gravity = Gravity.CENTER_HORIZONTAL }
        state = ui.text("", 15f, strong = true).apply { gravity = Gravity.CENTER }
        detail = ui.text("", 13f, Brand.MUTED).apply { gravity = Gravity.CENTER }
        words.addView(state)
        words.addView(detail, ui.gap(2))
        hero.addView(words, FrameLayout.LayoutParams(ui.dp(170), WRAP_CONTENT, Gravity.CENTER).apply { topMargin = ui.dp(50) })
        list.addView(hero, ui.gap(18))
        power = ui.button("", tap = ::switchPower)
        list.addView(power, ui.gap(18))
        howTo = ui.text("In the next screen, tap ${Brand.NAME} and switch it on. Android calls this Accessibility access. It lets the radar see pictures in the apps you choose.\n\nGreyed out? Open the phone's App info for ${Brand.NAME}, tap the three dots and choose Allow restricted settings.", 14f, SOFT_TEXT)
            .apply { setLineSpacing(0f, 1.2f) }
        list.addView(howTo, ui.gap(14))

        voices = Tile(Glyphs.VOICE, "Voices") { if (VoiceService.on) switchVoice(false) else whenReady { switchVoice(true) } }
        calls = Tile(Glyphs.PHONE, "Calls") { if (CallService.on) stopCall() else whenReady(::askConsent) }
        list.addView(pair(voices, calls), ui.gap(28))
        val tip = ui.row().apply { background = ui.shape(Brand.TILE, 26); setPadding(ui.dp(18), ui.dp(16), ui.dp(18), ui.dp(16)) }
        tip.addView(GlyphView(this, Glyphs.TEXT, Brand.ACCENT), LinearLayout.LayoutParams(ui.dp(24), ui.dp(24)))
        tip.addView(ui.text("To check text, select at least 120 words in any app and choose ${Brand.NAME}.", 14f, SOFT_TEXT).apply { setPadding(ui.dp(16), 0, 0, 0) })
        list.addView(tip, ui.gap(12))

        section("Where checks run")
        val card = card()
        val seg = ui.row().apply { background = ui.shape(Brand.BACKGROUND, 24); ui.dp(4).let { setPadding(it, it, it, it) } }
        laptop = choice("Laptop") { pickEngine(false) }
        phone = choice("This phone") { pickEngine(true) }
        for (c in listOf(laptop, phone)) seg.addView(c, LinearLayout.LayoutParams(0, ui.dp(44), 1f))
        card.addView(seg, ui.gap(0))
        engineNote = ui.text("", 14f, SOFT_TEXT)
        card.addView(engineNote, ui.gap(14))
        val lan = ui.column()
        val address = field("Address, like 192.168.137.1:8756", prefs.lanAddress, InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI)
        val code = field("Pairing code", prefs.pairingCode, InputType.TYPE_CLASS_NUMBER)
        lan.addView(address)
        lan.addView(code, ui.gap(10))
        lan.addView(ui.button("Connect") {
            prefs.lanAddress = address.text.toString()
            prefs.pairingCode = code.text.toString()
            engineNote.text = "Connecting"
            getSystemService(android.view.inputmethod.InputMethodManager::class.java).hideSoftInputFromWindow(list.windowToken, 0)
            RadarService.instance?.reconnect(::refresh) ?: refresh()
        }, ui.gap(12))
        lan.visibility = View.GONE
        card.addView(ui.text("Connect without a cable", 14f, Brand.ACCENT, true).apply {
            gravity = Gravity.CENTER_VERTICAL
            minHeight = ui.dp(48)
            setOnClickListener { lan.visibility = if (lan.visibility == View.GONE) View.VISIBLE else View.GONE }
        })
        card.addView(lan)
        list.addView(card, ui.gap(12))

        section("What you see")
        val seen = card()
        seen.addView(pick("Tag only AI", "Tag everything", { prefs.tagAll }) { prefs.tagAll = it }, ui.gap(0))
        seen.addView(pick("Hide the pill", "Keep the pill", { prefs.keepPill }) { prefs.keepPill = it }, ui.gap(8))
        seen.addView(ui.text("A hidden pill still comes back when it finds AI. In TikTok every video gets a tag, and a tap on the pill shows the evidence.", 14f, SOFT_TEXT), ui.gap(12))
        seen.setPadding(ui.dp(16), ui.dp(16), ui.dp(16), ui.dp(16))
        list.addView(seen, ui.gap(12))

        section("Apps it watches")
        list.addView(ui.text("Every other app is ignored.", 14f, Brand.MUTED), ui.gap(2))
        val apps = FlowLayout(this, ui.dp(8))
        Prefs.APPS.entries.filter { installed(it.key) }.forEach { (pkg, name) -> apps.addView(chip(pkg, name)) }
        list.addView(if (apps.childCount > 0) apps else ui.text("None of the supported apps are installed yet.", 15f, SOFT_TEXT), ui.gap(12))

        section("Your privacy")
        list.addView(ui.text("Pictures and sound are checked on this phone or your own laptop, then dropped. Nothing is saved. Checks stay on your own devices unless you tap Deep check, which sends up to 3 pictures of that video to Sightengine, an outside company.", 14f, SOFT_TEXT)
            .apply { setLineSpacing(0f, 1.2f) }, ui.gap(6))
    }

    override fun onPause() {
        RadarService.onChange = null
        super.onPause()
    }

    override fun onResume() {
        super.onResume()
        RadarService.onChange = { runOnUiThread(::refresh) }
        refresh()
        RadarService.instance?.reconnect(::refresh)
    }

    private fun switchPower() {
        if (RadarService.instance == null) startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        else { prefs.active = !prefs.active; refresh() }
    }

    /** Voices and calls need the radar and the laptop. Says what is missing on the tiles themselves. */
    private fun whenReady(go: () -> Unit) {
        val radar = RadarService.instance
        fun say(s: String) { if (!VoiceService.on) voices.set(false, s); if (!CallService.on) calls.set(false, s) }
        if (radar == null) return say("Turn the radar on first")
        if (radar.laptopReady) return go()
        if (prefs.phoneOnly) return say("Needs the laptop")
        say("Looking for the laptop")
        radar.reconnect { refresh(); if (radar.laptopReady) go() else say(radar.trouble ?: "Laptop not connected") }
    }

    private fun pickEngine(phoneOnly: Boolean) {
        prefs.phoneOnly = phoneOnly
        refresh()
        RadarService.instance?.reconnect(::refresh)
    }

    // --- voice: needs the sound permission, then Android's own "share your screen" question ---
    private var asking = false

    private fun switchVoice(want: Boolean) {
        if (!want) {
            asking = false
            stopService(Intent(this, VoiceService::class.java))
            list.postDelayed(::refresh, 400)
        } else if (asking) {
            return
        } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            asking = true
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1)
        } else {
            askCapture()
        }
    }

    private fun askCapture() {
        asking = true
        val m = getSystemService(MediaProjectionManager::class.java)
        startActivityForResult(
            if (Build.VERSION.SDK_INT >= 34) m.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
            else m.createScreenCaptureIntent(), 2)
    }

    override fun onRequestPermissionsResult(code: Int, names: Array<String>, results: IntArray) {
        val ok = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        if (code == CALL) { if (ok) startCall() } else if (ok) askCapture() else asking = false
        refresh()
    }

    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        if (code == 2 && result == RESULT_OK && data != null) {
            startForegroundService(Intent(this, VoiceService::class.java).putExtra("consent", data))
            list.postDelayed({ asking = false; refresh() }, 1500)
        } else {
            asking = false
            refresh()
        }
    }

    // --- calls: one call at a time, only after the person confirms that everyone agreed ---
    /** Listens to the sound around the phone for two minutes instead of waiting for a call. */
    private var nearby = false

    private fun askConsent() {
        val d = Dialog(this).apply { requestWindowFeature(Window.FEATURE_NO_TITLE) }
        val sheet = ui.column(22).apply { background = ui.shape(Brand.TILE, 30) }
        sheet.addView(ui.text("Check a call", 22f, strong = true))
        sheet.addView(ui.text("Listens for signs that the caller's voice was made by AI.", 15f, SOFT_TEXT), ui.gap(6))
        for ((g, s) in listOf(
            Glyphs.VOICE to "Uses your microphone, so turn the speaker on. It hears everyone in the room.",
            Glyphs.CHIP to "Sound goes to your own laptop, a few seconds at a time. It is never recorded or saved.",
            Glyphs.PHONE to "Works for one call, then switches off.",
            Glyphs.ASK to "It misses some AI voices. If a caller asks for money or codes, hang up and call them back on a number you know.",
        )) {
            val r = ui.row()
            r.addView(GlyphView(this, g, Brand.ACCENT), LinearLayout.LayoutParams(ui.dp(20), ui.dp(20)))
            r.addView(ui.text(s, 14.5f, Brand.TEXT).apply { setPadding(ui.dp(14), 0, 0, 0); setLineSpacing(0f, 1.15f) })
            sheet.addView(r, ui.gap(16))
        }
        val go = ui.button("Start checking") { d.dismiss(); nearby = false; startCall() }
        val near = ui.button("Try it without a call", main = false) { d.dismiss(); nearby = true; startCall() }
        val agree = CheckBox(this).apply {
            text = "Everyone it can hear has agreed"
            textSize = 15f
            setTextColor(Brand.TEXT)
            buttonTintList = ColorStateList.valueOf(Brand.ACCENT)
            minHeight = ui.dp(48)
            setPadding(ui.dp(8), 0, 0, 0)
            setOnCheckedChangeListener { _, ok -> for (b in listOf(go, near)) { b.isEnabled = ok; b.alpha = if (ok) 1f else .35f } }
        }
        for (b in listOf(go, near)) { b.isEnabled = false; b.alpha = .35f }
        sheet.addView(agree, ui.gap(18))
        sheet.addView(ui.text("Listening to a private call without consent can be a crime, including in the UAE.", 13f, Brand.UNSURE), ui.gap(2))
        sheet.addView(go, ui.gap(16))
        sheet.addView(near, ui.gap(8))
        sheet.addView(ui.button("Cancel", main = false) { d.dismiss() }, ui.gap(8))
        d.setContentView(ScrollView(this).apply { addView(sheet) })
        d.window!!.apply {
            setBackgroundDrawableResource(android.R.color.transparent)
            setGravity(Gravity.BOTTOM)
            setLayout(MATCH_PARENT, WRAP_CONTENT)
            ui.dp(12).let { decorView.setPadding(it, it, it, it) }
        }
        d.show()
    }

    private fun startCall() {
        val need = buildList {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) add(Manifest.permission.RECORD_AUDIO)
        }
        if (need.isNotEmpty()) {
            // The notification permission is asked along with it: that notification carries the stop button.
            requestPermissions((need + if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()).toTypedArray(), CALL)
            return
        }
        startForegroundService(Intent(this, CallService::class.java).putExtra(CallService.NEARBY, nearby))
        list.postDelayed(::refresh, 600)
    }

    private fun stopCall() {
        startService(Intent(this, CallService::class.java).setAction(CallService.STOP))
        list.postDelayed(::refresh, 900)
    }

    private fun refresh() {
        val radar = RadarService.instance
        val on = radar != null && prefs.active
        dial.set(on, prefs.checked)
        state.text = if (radar == null) "Radar is off" else if (on) "checked today" else "Radar is paused"
        detail.text = if (radar == null) "Not checking" else "${prefs.flagged} flagged as AI"
        howTo.visibility = if (radar == null) View.VISIBLE else View.GONE
        power.text = if (radar == null) "Turn on in settings" else if (on) "Pause radar" else "Resume radar"
        ui.tappable(power, if (on) Ui.SOFT else Brand.ACCENT, 26, ::switchPower)
        power.setTextColor(if (on) Brand.TEXT else Brand.ON_ACCENT)
        voices.set(VoiceService.on || asking, if (VoiceService.on) "Checking in videos" else "Off")
        calls.set(CallService.on, if (CallService.listening) "Listening, tap to stop" else if (CallService.on) "Waiting for a call" else "Off")
        engineNote.text = radar?.engineStatus() ?: "Turn the radar on to connect"
        pickers.forEach { it() }
        for ((v, picked) in listOf(laptop to !prefs.phoneOnly, phone to prefs.phoneOnly)) {
            v.background = if (picked) ui.shape(Brand.ACCENT, 20) else null
            v.setTextColor(if (picked) Brand.ON_ACCENT else SOFT_TEXT)
            v.isSelected = picked
        }
    }

    /** Two choices side by side; [get] is true when the second one is picked. */
    private fun pick(first: String, second: String, get: () -> Boolean, set: (Boolean) -> Unit): View {
        val row = ui.row().apply { background = ui.shape(Brand.BACKGROUND, 24); ui.dp(4).let { setPadding(it, it, it, it) } }
        val sides = ArrayList<TextView>()
        fun paint() = sides.forEachIndexed { i, v ->
            val picked = (i == 1) == get()
            v.background = if (picked) ui.shape(Brand.ACCENT, 20) else null
            v.setTextColor(if (picked) Brand.ON_ACCENT else SOFT_TEXT)
            v.isSelected = picked
        }
        for ((i, s) in listOf(first, second).withIndex()) {
            sides.add(choice(s) { set(i == 1); paint() })
            row.addView(sides[i], LinearLayout.LayoutParams(0, ui.dp(44), 1f))
        }
        pickers.add(::paint)
        paint()
        return row
    }

    private val pickers = ArrayList<() -> Unit>()

    private fun installed(pkg: String) = runCatching { packageManager.getPackageInfo(pkg, 0) }.isSuccess

    /** A square switch: dark when off, filled with the brand colour when on. */
    private inner class Tile(rows: List<String>, name: String, tap: () -> Unit) : LinearLayout(this@MainActivity) {
        private val glyph = GlyphView(context, rows, Brand.ACCENT)
        private val title = ui.text(name, 18f, strong = true)
        private val note = ui.text("", 13.5f, Brand.MUTED)
        private var lit: Boolean? = null
        private val click = tap

        init {
            orientation = VERTICAL
            minimumHeight = ui.dp(138)
            ui.dp(18).let { setPadding(it, it, it, it) }
            addView(glyph, LayoutParams(ui.dp(30), ui.dp(30)))
            addView(View(context), LayoutParams(1, 0, 1f))
            addView(title)
            addView(note, ui.gap(2))
        }

        fun set(on: Boolean, s: String) {
            note.text = s
            contentDescription = "${title.text}, $s"
            if (lit == on) return
            lit = on
            ui.tappable(this, if (on) Brand.ACCENT else Brand.TILE, 26, click)
            glyph.tint(if (on) Brand.ON_ACCENT else Brand.ACCENT)
            title.setTextColor(if (on) Brand.ON_ACCENT else Brand.TEXT)
            note.setTextColor(if (on) Brand.ON_ACCENT else Brand.MUTED)
        }
    }

    private fun pair(a: View, b: View) = LinearLayout(this).apply {
        addView(a, LinearLayout.LayoutParams(0, ui.dp(142), 1f))
        addView(b, LinearLayout.LayoutParams(0, ui.dp(142), 1f).apply { marginStart = ui.dp(12) })
    }

    private fun section(s: String) = list.addView(ui.text(s, 18f, strong = true), ui.gap(32))

    private fun card() = ui.column(16).apply { background = ui.shape(Brand.TILE, 26); setPadding(ui.dp(16), ui.dp(16), ui.dp(16), ui.dp(8)) }

    private fun choice(s: String, tap: () -> Unit) = ui.text(s, 15f, strong = true).apply { gravity = Gravity.CENTER; setOnClickListener { tap() } }

    private fun chip(pkg: String, name: String) = ui.text(name, 15f, strong = true).apply {
        gravity = Gravity.CENTER
        minHeight = ui.dp(48)
        setPadding(ui.dp(18), 0, ui.dp(18), 0)
        fun paint() {
            val on = prefs.watches(pkg)
            ui.tappable(this, if (on) Brand.ACCENT else Brand.TILE, 24) { prefs.setWatches(pkg, !prefs.watches(pkg)); paint() }
            setTextColor(if (on) Brand.ON_ACCENT else Brand.MUTED)
            contentDescription = "$name, ${if (on) "watched" else "ignored"}"
        }
        paint()
    }

    private fun field(label: String, value: String, type: Int) = EditText(this).apply {
        hint = label
        setText(value)
        inputType = type
        textSize = 16f
        setTextColor(Brand.TEXT)
        setHintTextColor(Brand.MUTED)
        background = ui.shape(Brand.BACKGROUND, 18)
        setPadding(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(14))
    }

    companion object {
        private const val CALL = 3
        private const val SOFT_TEXT = 0xFFC3CAD6.toInt()
    }
}
