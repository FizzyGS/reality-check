package com.realitycheck.app

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL

/** Sends pictures to the laptop when it is reachable, and falls back to the phone model when it is not. [trouble] then says so. */
class Engine(ctx: Context, private val prefs: Prefs) {
    private val phone by lazy { PhoneModel(ctx) }
    @Volatile private var base: String? = null
    @Volatile private var lastTry = 0L
    @Volatile private var laptopEdges = Edges(0.2f, 0.8f, 0.9f)
    @Volatile var status = "Starting"
        private set
    @Volatile private var wrongCode = false

    /** Looks for the laptop: first over USB (adb reverse), then at the Wi-Fi address. At most every 3 s. */
    fun findLaptop(force: Boolean = false): Boolean {
        val now = SystemClock.elapsedRealtime()
        if (prefs.phoneOnly) {
            base = null
        } else if (force || base == null && now - lastTry > 3000) {
            lastTry = now
            var refused = false
            val options = listOf(CABLE, prefs.lanAddress).filter { it.isNotBlank() }
            base = options.firstOrNull { a ->
                runCatching {
                    val con = open("http://$a/health", 700, 3000)
                    try {
                        if (con.responseCode == 401) refused = true
                        val health = JSONObject(con.inputStream.bufferedReader().readText())
                        val bands = health.getJSONObject("bands")
                        deepReady = health.optBoolean("deep")
                        laptopEdges = Edges(bands.getDouble("likely_real").toFloat(), bands.getDouble("likely_ai").toFloat(),
                            bands.getDouble("video_likely_ai").toFloat())
                        true
                    } finally {
                        con.disconnect()
                    }
                }.getOrDefault(false)
            }
            wrongCode = refused && base == null
        }
        status = describe()
        return base != null
    }

    val onLaptop get() = base != null

    /** The laptop has the Sightengine keys and the check passed our test. Otherwise the app does not mention it. */
    @Volatile var deepReady = false
        private set

    /** Why the laptop is not used although the person chose it, short enough for the pill. Null when all is well. */
    val trouble get() = if (prefs.phoneOnly || base != null) null else if (wrongCode) "Wrong pairing code" else "Laptop not connected"

    private fun describe() = when {
        prefs.phoneOnly -> "Pictures are checked on this phone, also without internet. Voices, calls and text need the laptop."
        base == CABLE -> "Connected to your laptop by cable"
        base != null -> "Connected to your laptop over Wi-Fi"
        wrongCode -> "Wrong pairing code. Type the code from the black window on your laptop."
        else -> "Laptop not connected. Pictures are checked on this phone for now, which finds less."
    }

    /** [video]: the pictures are frames of a video. The laptop has a separate check for those. */
    fun scan(crops: List<Bitmap>, video: Boolean = false): List<Verdict?> {
        if (crops.isEmpty()) return emptyList()
        if (findLaptop()) {
            runCatching { return laptop(crops, video) }.onFailure {
                Log.w(TAG, "laptop scan failed, using the phone model: $it")
                base = null
                lastTry = SystemClock.elapsedRealtime()
                status = describe()
            }
        }
        return crops.map { c ->
            val t = SystemClock.elapsedRealtime()
            runCatching {
                val p = phone.score(c)
                Verdict(p, phone.edges.band(p, video), "Phone model", SystemClock.elapsedRealtime() - t)
            }.onFailure { Log.e(TAG, "phone model failed", it) }.getOrNull()
        }
    }

    /** The band edges that belong to whichever engine produced this verdict. */
    fun edgesFor(v: Verdict) = if (v.engine == "Phone model") phone.edges else laptopEdges

    private fun open(url: String, connect: Int, read: Int) = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = connect
        readTimeout = read
        setRequestProperty("X-Pairing-Code", prefs.pairingCode)
    }

    /** The picture as an uncompressed 32-bit BMP file. */
    private fun bmp(b: Bitmap): ByteArray {
        val px = IntArray(b.width * b.height).also { b.getPixels(it, 0, b.width, 0, 0, b.width, b.height) }
        val buf = java.nio.ByteBuffer.allocate(54 + px.size * 4).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        buf.put('B'.code.toByte()).put('M'.code.toByte()).putInt(54 + px.size * 4).putInt(0).putInt(54)
        // A negative height means the first row is the top one.
        buf.putInt(40).putInt(b.width).putInt(-b.height).putShort(1).putShort(32).putInt(0).putInt(px.size * 4)
        buf.putInt(0).putInt(0).putInt(0).putInt(0)
        buf.asIntBuffer().put(px)
        return buf.array()
    }

    /** Sends pictures to [path] on the laptop, each written by [pack], and returns the answer. */
    private fun upload(path: String, pics: List<Bitmap>, read: Int, source: String = "screen", pack: (Bitmap, ByteArrayOutputStream) -> Unit): JSONObject {
        val t = SystemClock.elapsedRealtime()
        val mark = "rc${System.nanoTime()}"
        val body = ByteArrayOutputStream()
        fun text(s: String) = body.write(s.toByteArray())
        text("--$mark\r\nContent-Disposition: form-data; name=\"source\"\r\n\r\n$source\r\n")
        pics.forEachIndexed { i, c ->
            text("--$mark\r\nContent-Disposition: form-data; name=\"files\"; filename=\"$i\"\r\nContent-Type: application/octet-stream\r\n\r\n")
            pack(c, body)
            text("\r\n")
        }
        text("--$mark--\r\n")
        Log.d(TAG, "packed ${pics.size} pictures, ${body.size() / 1024} KB in ${SystemClock.elapsedRealtime() - t} ms")
        val con = open("http://$base/$path", 700, read)
        try {
            con.requestMethod = "POST"
            con.doOutput = true
            con.setRequestProperty("Content-Type", "multipart/form-data; boundary=$mark")
            con.setFixedLengthStreamingMode(body.size())
            con.outputStream.use { body.writeTo(it) }
            check(con.responseCode == 200) { "engine answered ${con.responseCode}" }
            return JSONObject(con.inputStream.bufferedReader().readText())
        } finally {
            con.disconnect()
        }
    }

    private fun laptop(crops: List<Bitmap>, video: Boolean): List<Verdict?> {
        val t = SystemClock.elapsedRealtime()
        val cable = base == CABLE
        val res = upload("scan", crops, 6000, if (video) "video" else "screen") { c, out ->
            // Lossless on purpose: another round of JPEG wipes out the faint traces the scan looks for. Packing a PNG
            // is slow on a phone, so over the cable the pixels go as they are; Wi-Fi gets the smaller PNG.
            if (cable) out.write(bmp(c)) else c.compress(Bitmap.CompressFormat.PNG, 100, out)
        }.getJSONArray("results")
        val ms = SystemClock.elapsedRealtime() - t
        return List(res.length()) { i ->
            val r = res.getJSONObject(i)
            if (r.isNull("p")) null
            else Verdict(r.getDouble("p").toFloat(), bandOf(r.getString("band")), "Laptop engine", ms, known = if (r.isNull("known")) null else r.getString("known"))
        }
    }

    /** Answer of the outside detector. [problem] says why there is none. */
    class Deep(val p: Float, val ai: Boolean, val maker: String?, val pictures: Int, val problem: String?)

    /** Only after a tap on Deep check: the laptop passes these pictures on to Sightengine, an outside company. */
    fun deep(pics: List<Bitmap>): Deep {
        fun no(s: String) = Deep(0f, false, null, 0, s)
        if (!findLaptop(force = true)) return no(trouble ?: "Needs the laptop")
        return runCatching {
            val r = upload("deep", pics, 40000) { c, out -> c.compress(Bitmap.CompressFormat.JPEG, 95, out) }
            if (r.isNull("p")) no(r.getString("problem"))
            else Deep(r.getDouble("p").toFloat(), r.getBoolean("ai"), if (r.isNull("maker")) null else r.getString("maker"), r.getInt("pictures"), null)
        }.getOrElse { Log.w(TAG, "deep check failed: $it"); no("No answer, try again") }
    }

    /** 16-bit mono sound at 16 kHz -> verdict, or null when there was not enough speech or no laptop. */
    fun scanVoice(pcm: ByteArray): Verdict? {
        if (!findLaptop()) return null
        val t = SystemClock.elapsedRealtime()
        val con = open("http://$base/scan-audio", 700, 8000)
        try {
            con.requestMethod = "POST"
            con.doOutput = true
            con.setRequestProperty("Content-Type", "application/octet-stream")
            con.setFixedLengthStreamingMode(pcm.size)
            con.outputStream.use { it.write(pcm) }
            check(con.responseCode == 200) { "engine answered ${con.responseCode}" }
            val r = JSONObject(con.inputStream.bufferedReader().readText())
            if (r.isNull("p")) return null
            return Verdict(r.getDouble("p").toFloat(), bandOf(r.getString("band")), "Laptop engine", SystemClock.elapsedRealtime() - t)
        } finally {
            con.disconnect()
        }
    }

    class TextResult(val band: Band?, val words: Int, val reason: String?)

    /** Text the person selected. Null when the laptop is not reachable: the phone has no text model. */
    fun scanText(text: String): TextResult? {
        if (!findLaptop(force = true)) return null
        val data = text.take(12000).toByteArray()
        val con = open("http://$base/scan-text", 700, 10000)
        try {
            con.requestMethod = "POST"
            con.doOutput = true
            con.setRequestProperty("Content-Type", "text/plain; charset=utf-8")
            con.setFixedLengthStreamingMode(data.size)
            con.outputStream.use { it.write(data) }
            check(con.responseCode == 200) { "engine answered ${con.responseCode}" }
            val r = JSONObject(con.inputStream.bufferedReader().readText())
            return TextResult(if (r.isNull("band")) null else bandOf(r.getString("band")), r.getInt("words"),
                if (r.isNull("reason")) null else r.getString("reason"))
        } finally {
            con.disconnect()
        }
    }

    private fun bandOf(s: String) = when (s) {
        "likely_ai", "ai_declared" -> Band.LIKELY_AI
        "mixed" -> Band.MIXED
        "known_fake" -> Band.KNOWN
        "likely_real", "camera_signed" -> Band.LIKELY_REAL
        else -> Band.UNVERIFIED
    }

    companion object { const val TAG = "RealityCheck"; private const val CABLE = "127.0.0.1:8756" }
}
