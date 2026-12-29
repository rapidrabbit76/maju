package dev.yslee.maju

import java.nio.ByteBuffer
import kotlin.math.abs

/** 스캔 중에는 각 모서리 주변의 작은 밝기 패치만 다음 프레임까지 보관한다. */
class ScanTracks {
    data class Track(val id: Int, val x: Double, val y: Double)

    private class Feature(val id: Int, val x: Int, val y: Int, val patch: IntArray)
    private class Corner(val x: Int, val y: Int, val score: Int)

    private var previous = emptyList<Feature>()
    private var nextId = 1
    private var lastWidth = 0
    private var lastHeight = 0

    fun reset() {
        previous = emptyList()
        nextId = 1
    }

    fun sample(y: ByteBuffer, width: Int, height: Int, rowStride: Int, pixelStride: Int, rotation: Int): List<Track> {
        val longest = maxOf(width, height)
        val step = (longest - 1) / 192 + 1
        val w = width / step
        val h = height / step
        if (w <= 2 * RADIUS || h <= 2 * RADIUS) {
            previous = emptyList()
            return emptyList()
        }
        val pixels = IntArray(w * h)
        val samples = minOf(step, 4)
        for (row in 0 until h) for (col in 0 until w) {
            val start = y.position() + row * step * rowStride + col * step * pixelStride
            var sum = 0
            for (dy in 0 until samples) for (dx in 0 until samples) {
                val offset = (dy * step / samples) * rowStride + (dx * step / samples) * pixelStride
                sum += y.get(start + offset).toInt() and 255
            }
            pixels[row * w + col] = sum / (samples * samples)
        }

        val found = ArrayList<Feature>(LIMIT)
        fun free(x: Int, y: Int) = found.none { abs(it.x - x) < SPACING && abs(it.y - y) < SPACING }
        if (width == lastWidth && height == lastHeight) {
            for (old in previous) {
                val at = match(pixels, w, h, old.patch, old.x, old.y)
                if (at < 0 || !free(at % w, at / w) || score(pixels, w, at) < MIN_SCORE) continue
                found.add(Feature(old.id, at % w, at / w, patch(pixels, w, at)))
            }
        }
        if (found.size < LIMIT) {
            for (corner in corners(pixels, w, h)) {
                if (!free(corner.x, corner.y)) continue
                val at = corner.y * w + corner.x
                val block = patch(pixels, w, at)
                if (match(pixels, w, h, block, corner.x, corner.y) != at) continue
                found.add(Feature(nextId++, corner.x, corner.y, block))
                if (found.size == LIMIT) break
            }
        }
        previous = found
        lastWidth = width
        lastHeight = height
        return found.map {
            val left = (width / 2.0 - (it.x + .5) * step) / longest
            val up = (height / 2.0 - (it.y + .5) * step) / longest
            when (rotation) {
                90 -> Track(it.id, -up, left)
                180 -> Track(it.id, -left, -up)
                270 -> Track(it.id, up, -left)
                else -> Track(it.id, left, up)
            }
        }
    }

    private fun corners(pixels: IntArray, w: Int, h: Int): List<Corner> {
        val candidates = ArrayList<Corner>()
        for (top in RADIUS until h - RADIUS step SPACING) {
            for (left in RADIUS until w - RADIUS step SPACING) {
                var best = MIN_SCORE - 1
                var at = -1
                for (y in top until minOf(top + SPACING, h - RADIUS)) {
                    for (x in left until minOf(left + SPACING, w - RADIUS)) {
                        val s = score(pixels, w, y * w + x)
                        if (s > best) {
                            best = s
                            at = y * w + x
                        }
                    }
                }
                if (at >= 0) candidates.add(Corner(at % w, at / w, best))
            }
        }
        return candidates.sortedByDescending { it.score }
    }

    // 구조 텐서의 det / trace. 한 방향으로만 밝기가 변하는 선은 점수가 낮다.
    private fun score(p: IntArray, w: Int, at: Int): Int {
        var xx = 0
        var yy = 0
        var xy = 0
        for (dy in -1..1) for (dx in -1..1) {
            val i = at + dy * w + dx
            val x = p[i + 1] - p[i - 1]
            val y = p[i + w] - p[i - w]
            xx += x * x
            yy += y * y
            xy += x * y
        }
        if (xx + yy == 0) return 0
        return ((xx.toLong() * yy - xy.toLong() * xy) / (xx + yy)).toInt()
    }

    private fun patch(p: IntArray, w: Int, at: Int) = IntArray(AREA) {
        p[at + (it / SIDE - RADIUS) * w + it % SIDE - RADIUS]
    }

    private fun match(p: IntArray, w: Int, h: Int, block: IntArray, x: Int, y: Int): Int {
        var best = MAX_ERROR + MAX_ERROR / 4 + 1
        var second = best
        var at = -1
        for (row in maxOf(RADIUS, y - SEARCH)..minOf(h - 1 - RADIUS, y + SEARCH)) {
            for (col in maxOf(RADIUS, x - SEARCH)..minOf(w - 1 - RADIUS, x + SEARCH)) {
                var error = 0
                var k = 0
                for (dy in -RADIUS..RADIUS) {
                    val start = (row + dy) * w + col - RADIUS
                    for (dx in 0 until SIDE) error += abs(p[start + dx] - block[k++])
                    if (error >= second) break
                }
                if (error < best) {
                    second = best
                    best = error
                    at = row * w + col
                } else if (error < second) {
                    second = error
                }
                if (second < 2 * AREA) return -1
            }
        }
        return if (best <= MAX_ERROR && second - best >= maxOf(2 * AREA, best / 4)) at else -1
    }

    private companion object {
        const val LIMIT = 48
        const val SPACING = 10
        const val MIN_SCORE = 4000
        const val SEARCH = 10
        const val RADIUS = 3
        const val SIDE = 2 * RADIUS + 1
        const val AREA = SIDE * SIDE
        const val MAX_ERROR = 18 * AREA
    }
}
