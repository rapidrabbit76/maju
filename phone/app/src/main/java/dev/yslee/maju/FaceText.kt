package dev.yslee.maju

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.text.TextPaint
import kotlin.math.max
import kotlin.math.min

/** 낱말 단위로 줄을 나눠 기억해 두는 글. StaticLayout은 한글을 낱말 중간에서 끊어서 쓰지 않는다. */
internal class FaceText(bold: Boolean = false) {
    val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create(if (bold) "sans-serif-bold" else "sans-serif-medium", if (bold) Typeface.BOLD else Typeface.NORMAL)
    }
    var text = ""
        private set
    var count = 0
        private set
    var line = 0f
        private set
    var wide = 0f
        private set
    val height get() = count * line
    private var from = IntArray(16)
    private var to = IntArray(16)
    private var long = FloatArray(16)

    fun wrap(value: String, limit: Float, size: Float, balance: Boolean = false, spacing: Float = 1.3f) {
        text = value
        paint.textSize = size
        line = size * spacing
        split(limit)
        if (balance && count in 2..6) {
            val lines = count
            var low = limit * .4f
            var high = limit
            repeat(7) {
                val mid = (low + high) / 2
                split(mid)
                if (count <= lines) high = mid else low = mid
            }
            split(high)
        }
        wide = 0f
        for (i in 0 until count) {
            long[i] = paint.measureText(text, from[i], to[i])
            wide = max(wide, long[i])
        }
    }

    /** 자리에 들어갈 때까지 글자를 줄인다. 가장 작은 크기로도 넘치면 false. */
    fun fit(value: String, limit: Float, tall: Float, big: Float, small: Float, balance: Boolean = false, spacing: Float = 1.3f, lines: Int = 99): Boolean {
        var size = max(big, small)
        while (true) {
            wrap(value, limit, size, balance, spacing)
            if (height <= tall && count <= lines && wide <= limit + 1) return true
            if (size <= small) return false
            size = max(small, size * .94f)
        }
    }

    private fun split(limit: Float) {
        count = 0
        var s = 0
        while (s < text.length) {
            if (text[s] == ' ') {
                s++
                continue
            }
            var best = s
            var end = s
            while (end < text.length && text[end] != '\n') {
                while (end < text.length && text[end] == ' ') end++
                while (end < text.length && text[end] != ' ' && text[end] != '\n') end++
                if (paint.measureText(text, s, end) > limit) {
                    if (best == s) best = s + max(1, paint.breakText(text, s, end, true, limit, null))
                    break
                }
                best = end
            }
            if (count == from.size) {
                from = from.copyOf(count * 2)
                to = to.copyOf(count * 2)
                long = long.copyOf(count * 2)
            }
            from[count] = s
            to[count++] = best
            s = best
            if (s < text.length && text[s] == '\n') s++
        }
    }

    fun lineOf(index: Int): Int {
        for (i in 0 until count) if (index <= to[i]) return i
        return max(0, count - 1)
    }

    /** align 0은 왼쪽, .5는 가운데. shown 글자까지만 그리지만 자리는 다 나온 때와 같다. */
    fun draw(canvas: Canvas, x: Float, top: Float, align: Float = 0f, shown: Int = Int.MAX_VALUE) {
        for (i in 0 until count) {
            if (from[i] >= shown) return
            row(canvas, i, x, top + i * line, align, shown)
        }
    }

    fun row(canvas: Canvas, i: Int, x: Float, top: Float, align: Float = 0f, shown: Int = Int.MAX_VALUE) {
        val base = top + (line - paint.ascent() - paint.descent()) / 2
        canvas.drawText(text, from[i], min(to[i], shown), x - long[i] * align, base, paint)
    }
}
