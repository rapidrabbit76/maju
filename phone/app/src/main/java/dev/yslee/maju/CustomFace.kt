package dev.yslee.maju

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Path
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import org.json.JSONObject

/** 콘솔에서 만든 얼굴. 값의 뜻은 brain/maju/faces.py와 web/face.js와 같다. */
internal class CustomFace(m: JSONObject) : FaceStyle(Color.parseColor(m.getString("color")), m.getDouble("wide").toFloat(), m.getDouble("tall").toFloat(), 1f,
    if (m.getString("brow") == "none") 0f else .26f) {
    override val space = m.getDouble("gap").toFloat()
    private val corner = m.getDouble("corner").toFloat()
    private val tilt = m.getDouble("tilt").toFloat()
    private val pupil = m.getDouble("pupil").toFloat()
    private val dark = Color.parseColor(m.getString("dark"))
    private val shine = m.getBoolean("shine")
    private val cheeks = m.getBoolean("cheeks")
    private val brow = m.getString("brow")
    private val rest = m.getString("mouth")
    /** 검은 눈동자는 칠하지 않고 뚫는다. MIUI가 검은 도형의 색을 뒤집기 때문이다. */
    private val hole = Color.luminance(dark) < .03f

    override fun eye(canvas: Canvas, e: Eye, t: Long) {
        canvas.save()
        canvas.rotate(-tilt * 57 * e.side)
        super.eye(canvas, e, t)
        canvas.restore()
    }

    override fun open(canvas: Canvas, e: Eye, t: Long) {
        if (e.changed()) {
            box.set(-e.w / 2, -e.h / 2, e.w / 2, e.h / 2)
            val r = min(e.w, e.h) * corner
            e.a.rewind()
            e.a.addRoundRect(box, r, r, Path.Direction.CW)
            lids(e.a, e)
            e.b.rewind()
            e.c.rewind()
            if (pupil > .05f && !e.closing) {
                val big = min(e.w, e.open) * pupil * .5f * (.6f + .4f * e.pupil)
                val x = e.gx * e.w * .17f
                val y = e.gy * e.open * .13f + (e.lid - e.low) * e.h * .3f - e.smile * e.h * .3f
                e.b.addCircle(x, y, big, Path.Direction.CW)
                e.b.op(e.a, Path.Op.INTERSECT)
                if (shine) {
                    e.c.addCircle(x - big * .36f, y - big * .4f, big * .28f, Path.Direction.CW)
                    e.c.op(e.b, Path.Op.INTERSECT)
                }
                e.a.op(e.b, Path.Op.DIFFERENCE)
            }
        }
        fill.color = main
        canvas.drawPath(e.a, fill)
        if (!hole) {
            fill.color = dark
            canvas.drawPath(e.b, fill)
        }
        fill.color = Color.WHITE
        canvas.drawPath(e.c, fill)
        brows(canvas, e)
    }

    override fun arch(canvas: Canvas, e: Eye, k: Float) {
        super.arch(canvas, e, k)
        if (e.arch > 0) brows(canvas, e)
    }

    private fun brows(canvas: Canvas, e: Eye) {
        if (brow == "none") return
        val x = e.w * .36f * e.side
        val y = -e.open * (.5f - e.lid * .7f) - e.w * .19f
        val a = y + e.slant * e.w * .55f
        val b = y - e.slant * e.w * .4f
        cut.rewind()
        cut.moveTo(-x, a)
        cut.quadTo(0f, (a + b) / 2 - e.w * .08f * (1 - abs(e.slant) * 2), x, b)
        line.color = main
        line.strokeWidth = e.w * if (brow == "bold") .13f else .065f
        canvas.drawPath(cut, line)
    }

    override fun idle(canvas: Canvas, x: Float, y: Float, half: Float, gap: Float, u: Float) {
        if (cheeks) {
            fill.color = PINK
            for (side in intArrayOf(-1, 1)) {
                val cx = x + side * (gap + u * wide * .42f)
                val cy = y + half + u * .16f
                box.set(cx - u * .2f, cy - u * .09f, cx + u * .2f, cy + u * .09f)
                canvas.drawOval(box, fill)
            }
        }
        val low = y + half + u * .3f
        val r = u * .2f
        line.color = main
        line.strokeWidth = u * .07f
        when (rest) {
            "flat" -> canvas.drawLine(x - r, low, x + r, low, line)
            "smile" -> {
                box.set(x - r, low - r, x + r, low + r * .8f)
                canvas.drawArc(box, 20f, 140f, false, line)
            }
            "cat" -> for (side in intArrayOf(-1, 1)) {
                val cx = x + side * r * .62f
                box.set(cx - r * .62f, low - r * .7f, cx + r * .62f, low + r * .5f)
                canvas.drawArc(box, 10f, 160f, false, line)
            }
            "open" -> {
                fill.color = main
                box.set(x - r * .55f, low - r * .6f, x + r * .55f, low + r * .7f)
                canvas.drawOval(box, fill)
            }
        }
    }

    override val room = if (rest == "none") 0f else max(0f, .5f)
}
