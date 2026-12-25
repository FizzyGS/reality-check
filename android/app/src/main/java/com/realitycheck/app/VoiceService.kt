package com.realitycheck.app

import android.annotation.SuppressLint
import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.Log
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread
import kotlin.math.sqrt

/**
 * Listens to the sound other apps play (never the microphone) and checks speech for synthetic voices.
 * Android asks for consent every time this starts, and an app can refuse to have its sound captured.
 */
class VoiceService : Service() {
    @Volatile private var running = false
    private var projection: MediaProjection? = null

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        val data = i?.getParcelableExtra<Intent>("consent")
        if (data == null || running) {
            if (!running) stopSelf()
            return START_NOT_STICKY
        }
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("voice", "Voice check", NotificationManager.IMPORTANCE_LOW))
        val note = Notification.Builder(this, "voice").setSmallIcon(R.drawable.ic_note)
            .setContentTitle("Checking voices in the apps you chose").build()
        startForeground(1, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
        val p = getSystemService(MediaProjectionManager::class.java).getMediaProjection(Activity.RESULT_OK, data)
        projection = p
        p.registerCallback(object : MediaProjection.Callback() {
            override fun onStop() = stopSelf()
        }, Handler(Looper.getMainLooper()))
        running = true
        on = true
        thread(name = "voice") { listen(p) }
        return START_NOT_STICKY
    }

    @SuppressLint("MissingPermission") // MainActivity asks for it before starting this service
    private fun listen(p: MediaProjection) {
        val conf = AudioPlaybackCaptureConfiguration.Builder(p)
            .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
            .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
            .addMatchingUsage(AudioAttributes.USAGE_GAME).build()
        val rec = AudioRecord.Builder().setAudioPlaybackCaptureConfig(conf)
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(RATE)
                .setChannelMask(AudioFormat.CHANNEL_IN_MONO).build())
            .setBufferSizeInBytes(RATE * 4).build()
        val clip = ByteBuffer.allocate(RATE * 2 * SECONDS).order(ByteOrder.LITTLE_ENDIAN)
        val part = ByteArray(RATE / 5 * 2)
        var alerted = 0L
        var parts = 0
        var silent = 0
        val audio = getSystemService(android.media.AudioManager::class.java)
        try {
            rec.startRecording()
            while (running) {
                val n = rec.read(part, 0, part.size)
                if (n <= 0) break
                if (++parts % 25 == 0) Log.d(Engine.TAG, "sound level ${loudness(part, n).toInt()} watching=${RadarService.instance?.watching}")
                // Something plays, yet not a single sample arrives: that app does not share its sound.
                silent = if (loudness(part, n) < 1 && audio.isMusicActive) silent + 1 else 0
                blocked = silent >= 15
                val radar = RadarService.instance
                if (radar == null || !radar.watching || loudness(part, n) < 60) continue // silence or another app
                clip.put(part, 0, minOf(n, clip.remaining()))
                if (clip.hasRemaining()) continue
                val v = runCatching { radar.scanVoice(clip.array().copyOf()) }
                    .onFailure { Log.w(Engine.TAG, "voice scan failed: $it") }.getOrNull()
                clip.clear()
                Log.i(Engine.TAG, "voice p=${v?.p} band=${v?.band} ms=${v?.ms}")
                val now = System.currentTimeMillis()
                if (v?.band == Band.LIKELY_AI && now - alerted > 15000) {
                    alerted = now
                    radar.voiceAlert(v)
                }
            }
        } catch (t: Throwable) {
            Log.e(Engine.TAG, "voice capture stopped", t)
        } finally {
            rec.release()
            stopSelf()
        }
    }

    override fun onDestroy() {
        running = false
        on = false
        blocked = false
        projection?.stop()
        RadarService.onChange?.invoke()
        super.onDestroy()
    }

    companion object {
        const val RATE = 16000
        const val SECONDS = 6
        @Volatile var on = false
            private set

        /** True while an app plays sound that Android does not let us hear. */
        @Volatile var blocked = false
            private set

        fun loudness(b: ByteArray, n: Int): Double {
            val s = ByteBuffer.wrap(b, 0, n).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
            var sum = 0.0
            val count = s.remaining()
            while (s.hasRemaining()) s.get().let { sum += it.toDouble() * it }
            return sqrt(sum / count)
        }
    }
}
