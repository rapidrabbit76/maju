package dev.yslee.maju

import java.nio.ByteBuffer
import kotlin.math.abs
import org.json.JSONArray
import org.json.JSONObject

internal class ZoneResult(val state: String, val cells: IntArray = IntArray(48)) {
    fun json(seq: Int, age: Int, clock: SpaceClock) = clock.packet("zone", seq, age)
        .put("state", state).put("cells", JSONArray(cells)).toString()
}

internal class ZoneFeed {
    private var clock: SpaceClock? = null
    private var seq = 0

    fun receive(text: String) {
        val message = runCatching { JSONObject(text) }.getOrNull() ?: return
        SpaceClock.parse(message)?.let { clock = it }
    }

    fun packet(result: ZoneResult, age: Int): String? = clock?.let { result.json(++seq, age, it) }

    fun clear() {
        clock = null
        seq = 0
    }
}

/** 비었다고 확인한 뒤에만 기준을 정한다. 멈춘 물체가 배경에 섞이지 않도록 기준을 고정한다. */
internal class Zone {
    private var baseline: IntArray? = null
    private var learned = -1
    private var confirmed = false
    private var lastFrame = -1L

    fun learn() {
        baseline = null
        confirmed = true
        lastFrame = -1L
        learned = 0
    }

    fun invalidate(): ZoneResult {
        baseline = null
        learned = -1
        return ZoneResult("invalid")
    }

    fun read(values: IntArray, taken: Long): ZoneResult {
        val gap = taken - lastFrame
        val stale = lastFrame >= 0 && gap !in 1..TIMEOUT
        lastFrame = taken
        if (stale) return invalidate()
        val average = values.average()
        if (average !in 35.0..225.0 || values.sumOf { abs(it - average) } < values.size * 6) return invalidate()
        if (!confirmed) return ZoneResult("learning")
        if (learned < 0) return ZoneResult("invalid")
        val ref = baseline ?: values.copyOf().also { baseline = it }
        val cells = IntArray(48)
        for (i in cells.indices) {
            var changed = 0
            for (j in i * SAMPLES until (i + 1) * SAMPLES) if (abs(values[j] - ref[j]) >= 24) changed++
            if (changed >= 6) cells[i] = 1
        }
        val count = cells.sum()
        if (count >= 24 || learned < 12 && count > 0) return invalidate()
        if (learned < 12) {
            for (i in ref.indices) ref[i] += (values[i] - ref[i]) / (learned + 1)
            learned++
            return ZoneResult("learning")
        }
        return ZoneResult(if (count == 0) "clear" else "blocked", cells)
    }

    companion object {
        const val TIMEOUT = 600L
        const val FRACTION = .6f
        private const val SAMPLES = 36

        fun sample(y: ByteBuffer, width: Int, height: Int, rowStride: Int, pixelStride: Int): IntArray {
            val left = width / 5
            val top = height / 5
            val out = IntArray(48 * SAMPLES)
            for (cell in 0 until 48) for (j in 0 until SAMPLES) {
                val x = left + (cell % 8 * 6 + j % 6 + .5) * (width * FRACTION / 48)
                val row = top + (cell / 8 * 6 + j / 6 + .5) * (height * FRACTION / 36)
                out[cell * SAMPLES + j] = y.get(y.position() + row.toInt() * rowStride + x.toInt() * pixelStride).toInt() and 255
            }
            return out
        }
    }
}
