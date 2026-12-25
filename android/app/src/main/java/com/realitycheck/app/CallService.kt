package com.realitycheck.app

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread

/**
 * Checks one call for a synthetic voice, through the microphone, so the speaker has to be on.
 *
 * Privacy rules this file keeps:
 * - It starts only by hand, for one call, after the person confirms that everyone on the call agreed.
 * - The microphone opens only while a call is running and closes with it. "Try it without a call" closes it after two minutes.
 * - Sound stays in memory for a few seconds, goes to the person's own laptop, and is never written to a file.
 * - The pill and a notification show it the whole time, both with a way to stop.
 */
class CallService : Service() {
    @Volatile private var running = false

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        if (i?.action == STOP || i == null) {
            running = false
            stopSelf()
            return START_NOT_STICKY
        }
        if (running) return START_NOT_STICKY
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel("call", "Call check", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 0, Intent(this, CallService::class.java).setAction(STOP), PendingIntent.FLAG_IMMUTABLE)
        val note = Notification.Builder(this, "call").setSmallIcon(R.drawable.ic_note).setOngoing(true)
            .setContentTitle("Listening for AI voices").setContentText("Nothing is recorded or saved.")
            .addAction(Notification.Action.Builder(null, "Stop listening", stop).build()).build()
        startForeground(2, note, if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0)
        running = true
        on = true
        nearby = i.getBooleanExtra(NEARBY, false)
        thread(name = "call") { run() }
        return START_NOT_STICKY
    }

    private fun say(s: String?, card: Boolean = false) = RadarService.instance?.callNote(s, card)

    private fun run() {
        val audio = getSystemService(AudioManager::class.java)
        fun inCall() = audio.mode == AudioManager.MODE_IN_CALL || audio.mode == AudioManager.MODE_IN_COMMUNICATION
        try {
            if (nearby) {
                val end = SystemClock.elapsedRealtime() + NEARBY_MS
                return listen { SystemClock.elapsedRealtime() < end }
            }
            say("Waiting for the call")
            val giveUp = SystemClock.elapsedRealtime() + WAIT_MS
            while (running && !inCall()) {
                if (SystemClock.elapsedRealtime() > giveUp) return
                SystemClock.sleep(500)
            }
            if (running) listen(::inCall)
        } catch (t: Throwable) {
            Log.e(Engine.TAG, "call check stopped", t)
        } finally {
            running = false
            on = false
            say(null)
            stopSelf()
        }
    }

    @SuppressLint("MissingPermission") // MainActivity asks for it before starting this service
    private fun listen(inCall: () -> Boolean) {
        val rate = VoiceService.RATE
        // During a call Android gives the microphone to an accessibility service only through this source.
        val rec = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, rate * 4)
        val clip = ByteBuffer.allocate(rate * 2 * VoiceService.SECONDS).order(ByteOrder.LITTLE_ENDIAN)
        val part = ByteArray(rate / 5 * 2)
        val scores = ArrayList<Float>()
        var quiet = 0
        var alerted = false
        try {
            rec.startRecording()
            listening = true
            say("Listening for speech", card = true)
            while (running && inCall()) {
                val n = rec.read(part, 0, part.size)
                if (n <= 0) break
                val level = VoiceService.loudness(part, n)
                if (level < 60) {
                    if (++quiet == 40) say(if (rec.activeRecordingConfiguration?.isClientSilenced == true) "Phone blocks the sound" else if (nearby) "Hold it closer" else "Turn the speaker on")
                    continue
                }
                quiet = 0
                clip.put(part, 0, minOf(n, clip.remaining()))
                if (clip.hasRemaining()) continue
                val v = runCatching { RadarService.instance?.scanVoice(clip.array()) }
                    .onFailure { Log.w(Engine.TAG, "call scan failed: $it") }.getOrNull()
                clip.array().fill(0)
                clip.clear()
                Log.i(Engine.TAG, "call p=${v?.p} ms=${v?.ms}")
                if (v == null) { say("No clear speech yet"); continue }
                scores.add(v.p)
                // One piece is never enough to call someone a machine.
                val p = joinFrames(scores.takeLast(5))
                if (scores.size < 2) { say("Checking the voice"); continue }
                val ai = p >= AI_EDGE
                say(if (ai) "Likely AI voice  · – · ·" else "No AI signs so far")
                if (ai && !alerted) {
                    alerted = true
                    RadarService.instance?.voiceAlert(v.copy(p = p, band = Band.LIKELY_AI, frames = scores.size))
                }
            }
        } finally {
            listening = false
            clip.array().fill(0)
            rec.release()
        }
    }

    override fun onDestroy() {
        running = false
        on = false
        super.onDestroy()
    }

    companion object {
        const val STOP = "stop"
        const val NEARBY = "nearby"
        private const val NEARBY_MS = 2 * 60_000L
        private const val WAIT_MS = 5 * 60_000L
        private const val AI_EDGE = 0.85f
        @Volatile var on = false
            private set

        /** True when it was started without a call. */
        @Volatile var nearby = false
            private set

        /** False while it still waits for the call: the microphone is closed then. */
        @Volatile var listening = false
            private set
    }
}
