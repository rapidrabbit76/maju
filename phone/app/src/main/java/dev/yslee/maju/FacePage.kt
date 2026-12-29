package dev.yslee.maju

import android.graphics.Canvas
import android.graphics.Color
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** 길게 읽는 화면. 넘치면 저절로 천천히 올라간다. */
internal class FacePage(private val title: String, lines: List<String>, private val seconds: Int, private val since: Long) {
    private class Item(val mark: String, val value: String) {
        val text = FaceText()
        var top = 0f
        var indent = 0f
    }

    private val items = lines.map { raw ->
        val m = MARK.find(raw)
        if (m == null) Item("", raw.trim()) else Item(if (m.groupValues[1].length > 1) m.groupValues[1] else "•", raw.substring(m.range.last + 1).trim())
    }
    private val head = FaceText(true)
    private val tag = FaceText(true)
    private var x = 0f
    private var top = 0f
    private var bottom = 0f
    private var total = 0f
    private var speed = 0f
    private var d = 1f
    private var headX = 0f
    private var headTop = 0f
    /** 올라가기 시작을 재는 때. 화면이 막 돌았으면 그때부터 다시 잰다. */
    var began = since
    var until = since + seconds * 1000L
        private set

    /** 정해진 시간 안에 다 못 읽을 만큼 길면 끝까지 보여준 뒤에 닫는다. */
    fun lay(left: Float, start: Float, right: Float, bottom: Float, headX: Float, body: Float, d: Float) {
        this.d = d
        x = left
        this.headX = headX
        this.bottom = bottom
        head.fit(title, right - headX, body * 3.2f, body * 1.34f, body * 1.05f, spacing = 1.25f)
        head.paint.color = FaceExtras.GREEN
        tag.paint.color = FaceExtras.GREEN
        tag.paint.textSize = body
        top = start + head.height + 12 * d
        headTop = start
        var y = 0f
        for (it in items) {
            it.indent = if (it.mark.isEmpty()) 0f else max(24 * d, tag.paint.measureText(it.mark) + 9 * d)
            it.text.wrap(it.value, right - left - it.indent, body, spacing = 1.42f)
            it.text.paint.color = Color.rgb(238, 236, 246)
            it.top = y
            y += max(it.text.height, body * .7f) + body * .42f
        }
        total = max(0f, y - body * .42f)
        pace()
    }

    /** 아래에 자막이 뜨면 읽을 자리가 줄어든다. */
    fun shrink(to: Float) {
        if (abs(to - bottom) < 1) return
        bottom = to
        pace()
    }

    private fun pace() {
        val over = max(0f, total - (bottom - top))
        speed = 0f
        until = since + seconds * 1000L
        if (over > 0) {
            val spare = seconds - (HOLD + REST) / 1000f
            speed = (over / max(spare, .1f)).coerceIn(9 * d, 22 * d)
            until = max(until, began + HOLD + REST + (over / speed * 1000).toLong())
        }
    }

    /** 올라가는 중이면 true. */
    fun draw(canvas: Canvas, t: Long, k: Float): Boolean {
        val alpha = (255 * k).toInt()
        head.paint.alpha = alpha
        head.draw(canvas, headX, headTop + (1 - k) * 14 * d)
        val over = max(0f, total - (bottom - top))
        val moved = if (over > 0) min(over, max(0f, (t - began - HOLD) / 1000f * speed)) else 0f
        val fade = 26 * d
        for (it in items) {
            val y = top + it.top - moved + (1 - k) * 22 * d
            if (y > bottom || y + it.text.height < top - it.text.line) continue
            for (i in 0 until it.text.count) {
                val row = y + i * it.text.line
                val a = min(if (moved > 0) (row - top + fade * .5f) / fade * 2 else 1f,
                    if (moved < over) (bottom - row - it.text.line * .7f) / fade else (bottom - row - it.text.line * .7f) / fade + 1).coerceIn(0f, 1f)
                if (a <= .02f) continue
                it.text.paint.alpha = (alpha * a).toInt()
                it.text.row(canvas, i, x + it.indent, row)
                if (i == 0 && it.mark.isNotEmpty()) {
                    tag.paint.alpha = (alpha * a).toInt()
                    canvas.drawText(it.mark, x, row + (it.text.line - it.text.paint.ascent() - it.text.paint.descent()) / 2, tag.paint)
                }
            }
        }
        return moved > 0 && moved < over
    }

    private companion object {
        const val HOLD = 5000L
        const val REST = 5000L
        val MARK = Regex("^\\s*(\\d{1,2}[.)]|[-•*])\\s+")
    }
}
