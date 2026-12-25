package com.realitycheck.app

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** The backup detector: a small vision transformer that runs entirely on the phone. */
class PhoneModel(ctx: Context) {
    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession
    val edges: Edges

    init {
        val meta = JSONObject(ctx.assets.open("phone_model.json").bufferedReader().readText())
        edges = Edges(meta.getDouble("likely_real").toFloat(), meta.getDouble("likely_ai").toFloat(),
            meta.getDouble("video_likely_ai").toFloat())
        // ONNX Runtime loads fastest from a real file, so copy it out of the APK once per version.
        val file = File(ctx.noBackupFilesDir, "phone_model_${meta.getString("version")}.onnx")
        if (!file.exists()) {
            ctx.noBackupFilesDir.listFiles { f -> f.name.endsWith(".onnx") }?.forEach { it.delete() }
            val tmp = File(file.path + ".tmp")
            ctx.assets.open("phone_model.onnx").use { i -> tmp.outputStream().use { i.copyTo(it) } }
            tmp.renameTo(file)
        }
        val opts = OrtSession.SessionOptions().apply {
            setIntraOpNumThreads(min(4, Runtime.getRuntime().availableProcessors()))
        }
        session = env.createSession(file.path, opts)
    }

    @Synchronized
    fun score(img: Bitmap): Float {
        val buf = ByteBuffer.allocateDirect(3 * SIZE * SIZE * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
        val px = IntArray(SIZE * SIZE)
        centreCrop(img).getPixels(px, 0, SIZE, 0, 0, SIZE, SIZE)
        for (c in 0..2) {
            val shift = 16 - 8 * c
            for (v in px) buf.put((((v shr shift) and 0xFF) / 255f - MEAN[c]) / STD[c])
        }
        buf.rewind()
        OnnxTensor.createTensor(env, buf, longArrayOf(1, 3, SIZE.toLong(), SIZE.toLong())).use { t ->
            session.run(mapOf("pixel_values" to t)).use { r ->
                val logit = (r[0] as OnnxTensor).floatBuffer.get(0)
                return 1f / (1f + exp(-logit))
            }
        }
    }

    /** Same steps as bench/phone_model.py: shorter side to 440 px, then the centre 384x384. */
    private fun centreCrop(src: Bitmap): Bitmap {
        // Halve first when shrinking a lot; a single bilinear step would skip pixels.
        var b = src
        while (min(b.width, b.height) >= RESIZE * 2) {
            b = Bitmap.createScaledBitmap(b, b.width / 2, b.height / 2, true)
        }
        val s = RESIZE.toFloat() / min(b.width, b.height)
        val w = max(SIZE, (b.width * s).roundToInt())
        val h = max(SIZE, (b.height * s).roundToInt())
        val out = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888)
        val m = Matrix().apply {
            setScale(w.toFloat() / b.width, h.toFloat() / b.height)
            postTranslate(-((w - SIZE) / 2).toFloat(), -((h - SIZE) / 2).toFloat())
        }
        Canvas(out).drawBitmap(b, m, Paint(Paint.FILTER_BITMAP_FLAG))
        return out
    }

    companion object {
        const val RESIZE = 440
        const val SIZE = 384
        val MEAN = floatArrayOf(0.48145466f, 0.4578275f, 0.40821073f)
        val STD = floatArrayOf(0.26862954f, 0.26130258f, 0.27577711f)
    }
}
