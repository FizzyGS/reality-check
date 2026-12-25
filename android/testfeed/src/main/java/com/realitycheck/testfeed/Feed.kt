package com.realitycheck.testfeed

import android.app.Activity
import android.content.Context
import android.graphics.Color
import android.graphics.SurfaceTexture
import android.media.MediaPlayer
import android.os.Bundle
import android.view.Gravity
import android.view.Surface
import android.view.TextureView
import android.view.View
import android.view.ViewGroup
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.accessibility.AccessibilityEvent
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.PagerSnapHelper
import androidx.recyclerview.widget.RecyclerView
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * A vertical feed that behaves like TikTok as far as the radar can see. feed.json next to the videos says what each page shows.
 * Extras: "quiet" sends no scroll events, "mute" hides all text from accessibility services.
 */
class Feed : Activity() {
    private lateinit var root: FrameLayout
    private var sheet: View? = null
    private var mute = false

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.attributes = window.attributes.apply { layoutInDisplayCutoutMode = 3 }
        mute = intent.getBooleanExtra("mute", false)
        val quiet = intent.getBooleanExtra("quiet", false)
        val dir = getExternalFilesDir(null)!!
        val items = JSONArray(File(dir, "feed.json").readText()).let { a -> List(a.length()) { a.getJSONObject(it) } }
        root = FrameLayout(this)
        val list = object : RecyclerView(this) {
            override fun sendAccessibilityEventUnchecked(e: AccessibilityEvent) {
                if (!quiet || e.eventType != AccessibilityEvent.TYPE_VIEW_SCROLLED) super.sendAccessibilityEventUnchecked(e)
            }
        }
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = object : RecyclerView.Adapter<Holder>() {
            override fun getItemCount() = items.size
            override fun onCreateViewHolder(p: ViewGroup, t: Int) = Holder(Page(p.context))
            override fun onBindViewHolder(h: Holder, i: Int) = h.page.bind(items[i], dir)
            override fun onViewRecycled(h: Holder) = h.page.stop()
        }
        PagerSnapHelper().attachToRecyclerView(list)
        root.addView(list, FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT))
        root.addView(text("LIVE        Following   |   For You", 15f), FrameLayout.LayoutParams(WRAP_CONTENT, dp(40), Gravity.TOP or Gravity.CENTER_HORIZONTAL).apply { topMargin = dp(38) })
        val bar = LinearLayout(this).apply { setBackgroundColor(Color.BLACK); gravity = Gravity.CENTER }
        for (s in listOf("Home", "Shop", "Create", "Inbox", "Profile")) bar.addView(text(s, 11f).apply { gravity = Gravity.CENTER }, LinearLayout.LayoutParams(0, MATCH_PARENT, 1f))
        root.addView(bar, FrameLayout.LayoutParams(MATCH_PARENT, dp(56), Gravity.BOTTOM))
        setContentView(root)
    }

    private class Holder(val page: Page) : RecyclerView.ViewHolder(page)

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun text(s: String, size: Float) = TextView(this).apply { text = s; textSize = size; setTextColor(Color.WHITE); setShadowLayer(3f, 0f, 1f, Color.BLACK) }

    inner class Page(ctx: Context) : FrameLayout(ctx) {
        private val video = TextureView(ctx)
        private val left = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL }
        private val right = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL }
        private var player: MediaPlayer? = null

        init {
            layoutParams = RecyclerView.LayoutParams(MATCH_PARENT, MATCH_PARENT)
            setBackgroundColor(Color.BLACK)
            addView(video, LayoutParams(MATCH_PARENT, MATCH_PARENT))
            addView(left, LayoutParams(dp(270), WRAP_CONTENT, Gravity.BOTTOM or Gravity.START).apply { bottomMargin = dp(66); leftMargin = dp(12) })
            addView(right, LayoutParams(dp(56), WRAP_CONTENT, Gravity.BOTTOM or Gravity.END).apply { bottomMargin = dp(80); rightMargin = dp(4) })
            if (mute) for (v in listOf(left, right)) v.visibility = View.INVISIBLE
        }

        fun bind(o: JSONObject, dir: File) {
            stop()
            left.removeAllViews()
            right.removeAllViews()
            left.addView(text(o.getString("author"), 16f))
            left.addView(text(o.getString("caption"), 14f).apply { maxLines = 3 })
            o.optString("label").takeIf { it.isNotEmpty() }?.let { left.addView(text(it, 12f).apply { setBackgroundColor(0x66000000) }) }
            left.addView(text("original sound - " + o.getString("author"), 13f))
            for ((name, n) in listOf("Like video." to o.getString("likes"), "Read or add comments." to o.getString("comments"), "Share video." to o.getString("shares"))) {
                right.addView(text(name.take(1), 26f).apply { gravity = Gravity.CENTER; contentDescription = "$name $n"; if (name.startsWith("Read")) setOnClickListener { openComments() } }, LinearLayout.LayoutParams(dp(48), dp(48)))
                right.addView(text(n, 12f).apply { gravity = Gravity.CENTER })
            }
            val file = File(dir, o.getString("file")).path
            video.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
                override fun onSurfaceTextureAvailable(t: SurfaceTexture, w: Int, h: Int) = play(file, t)
                override fun onSurfaceTextureSizeChanged(t: SurfaceTexture, w: Int, h: Int) = Unit
                override fun onSurfaceTextureDestroyed(t: SurfaceTexture): Boolean { stop(); return true }
                override fun onSurfaceTextureUpdated(t: SurfaceTexture) = Unit
            }
            video.surfaceTexture?.let { play(file, it) }
        }

        private fun play(file: String, t: SurfaceTexture) {
            stop()
            player = runCatching {
                MediaPlayer().apply {
                    setSurface(Surface(t))
                    setDataSource(file)
                    isLooping = true
                    setVolume(0f, 0f)
                    setOnVideoSizeChangedListener { _, w, h ->
                        if (w > 0) video.layoutParams = LayoutParams(MATCH_PARENT, this@Page.width * h / w, Gravity.CENTER)
                    }
                    setOnPreparedListener { it.start() }
                    prepareAsync()
                }
            }.getOrNull()
        }

        fun stop() { player?.release(); player = null }
    }

    private fun openComments() {
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.WHITE) }
        fun dark(s: String) = text(s, 15f).apply { setTextColor(Color.BLACK); setShadowLayer(0f, 0f, 0f, 0); setPadding(dp(14), dp(12), dp(14), dp(12)) }
        box.addView(dark("312 comments"))
        val list = RecyclerView(this)
        val words = listOf("AI-generated", "this is #aivideo #sora2", "fake!!", "Creator labeled as AI-generated", "wow", "so real") + List(30) { "comment $it" }
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = object : RecyclerView.Adapter<RecyclerView.ViewHolder>() {
            override fun getItemCount() = words.size
            override fun onCreateViewHolder(p: ViewGroup, t: Int) = object : RecyclerView.ViewHolder(dark("")) {}
            override fun onBindViewHolder(h: RecyclerView.ViewHolder, i: Int) { (h.itemView as TextView).text = words[i] }
        }
        box.addView(list, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        box.addView(EditText(this).apply { hint = "Add comment..." })
        sheet = box
        root.addView(box, FrameLayout.LayoutParams(MATCH_PARENT, resources.displayMetrics.heightPixels * 65 / 100, Gravity.BOTTOM))
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        sheet?.let { root.removeView(it); sheet = null } ?: @Suppress("DEPRECATION") super.onBackPressed()
    }
}
