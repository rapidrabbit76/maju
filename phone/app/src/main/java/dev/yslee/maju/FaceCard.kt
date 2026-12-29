package dev.yslee.maju

import android.graphics.Canvas
import android.graphics.Color
import kotlin.math.max

/** 멀리서도 읽히는 큰 값 하나와 짧은 설명. */
internal class FaceCard(private val title: String, private val value: String, lines: List<String>, val until: Long) {
    private val big = FaceText()
    private val head = FaceText(true)
    private val rows = lines.filter { it.isNotBlank() }.map { it to FaceText() }
    private var headX = 0f
    private var headY = 0f
    private var bigX = 0f
    private var bigY = 0f
    private var align = 0f
    private var rowX = 0f
    private var rowY = 0f
    private var gap = 0f
    var eyeX = 0f
        private set
    var eyeY = 0f
        private set

    fun lay(l: Float, t: Float, r: Float, b: Float, tall: Boolean, eye: Float, d: Float) {
        val w = r - l
        val h = b - t
        val half = eye * 1.62f
        gap = 10 * d
        if (tall) {
            val pad = 28 * d
            eyeX = l + pad + half
            eyeY = t + (if (h > w * 1.3f) 74 else 58) * d
            headX = l + pad
            head.fit(title, w - pad * 2, 80 * d, 28 * d, 20 * d)
            size(w - pad * 2, h * .3f)
            var under = 0f
            for ((text, row) in rows) {
                row.fit(text, w - pad * 2, h * .14f, 27 * d, 20 * d)
                under += row.height + gap
            }
            val top = eyeY + eye + 14 * d
            val all = head.height + big.height + under + 18 * d
            headY = top + max(0f, (b - 20 * d - top - all) * .38f)
            align = 0f
            bigX = headX
            bigY = headY + head.height
            rowX = headX
            rowY = bigY + big.height + 18 * d
        } else {
            val alone = rows.isEmpty()
            val room = w * if (alone) .86f else .5f
            size(room, h * .62f)
            head.fit(title, w * .7f, 40 * d, 24 * d, 17 * d, lines = 1)
            val left = if (alone) l + (w - half * 2 - 16 * d - head.wide) / 2 else l + w * .07f
            eyeX = left + half
            eyeY = t + h * .16f
            headX = left + half * 2 + 16 * d
            headY = eyeY - head.height / 2
            align = if (alone) .5f else 0f
            bigX = if (alone) l + w / 2 else l + w * .07f
            bigY = t + h * .58f - big.height / 2
            rowX = l + w * .62f
            var under = -gap
            for ((text, row) in rows) {
                row.fit(text, w * .33f, h * .17f, 25 * d, 16 * d)
                under += row.height + gap
            }
            rowY = max(eyeY + eye, t + h * .58f - under / 2)
        }
        big.paint.color = Color.WHITE
        head.paint.color = FaceExtras.GREEN
        for ((_, row) in rows) row.paint.color = Color.rgb(222, 220, 232)
    }

    /** 한 줄로 두면 너무 작아지는 말은 두 줄로 나눈다. */
    private fun size(w: Float, h: Float) {
        big.fit(value, w, h, h * .82f, h * .1f, spacing = 1.16f, lines = 1)
        val one = big.paint.textSize
        if (' ' !in value.trim()) return
        big.fit(value, w, h, h * .82f, h * .1f, spacing = 1.16f, lines = 2)
        if (big.paint.textSize < one * 1.25f) big.fit(value, w, h, one, one, spacing = 1.16f)
    }

    fun draw(canvas: Canvas, k: Float, d: Float) {
        val alpha = (255 * k).toInt()
        val rise = (1 - k) * 20 * d
        head.paint.alpha = alpha
        head.draw(canvas, headX, headY + rise)
        big.paint.alpha = alpha
        big.draw(canvas, bigX, bigY + rise, align)
        var y = rowY + rise
        for (i in rows.indices) {
            val row = rows[i].second
            row.paint.alpha = alpha
            row.draw(canvas, rowX, y)
            y += row.height + gap
        }
    }
}
